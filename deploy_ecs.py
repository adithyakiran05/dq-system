import os
import json
import time
import urllib.request
import boto3
from dotenv import load_dotenv

load_dotenv("middleware/.env")
load_dotenv("dqagent/.env")

REGION = os.getenv("AWS_REGION", "us-east-1")
ACCOUNT_ID = "233250434692"
VPC_ID = "vpc-087edfb33693f204e"
RDS_SG_ID = "sg-0580d1dee55efc890"
CLUSTER_NAME = "dq-platform-cluster"
SERVICE_NAME = "dq-middleware-service"
TASK_FAMILY = "dq-middleware-task"
IMAGE_URI = f"{ACCOUNT_ID}.dkr.ecr.{REGION}.amazonaws.com/dq-middleware:latest"


def ensure_iam_roles(iam):
    trust_policy = json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "ecs-tasks.amazonaws.com"},
            "Action": "sts:AssumeRole"
        }]
    })

    # 1. Execution Role
    exec_role_name = "ecsTaskExecutionRole"
    try:
        exec_arn = iam.get_role(RoleName=exec_role_name)["Role"]["Arn"]
    except iam.exceptions.NoSuchEntityException:
        exec_arn = iam.create_role(
            RoleName=exec_role_name,
            AssumeRolePolicyDocument=trust_policy,
        )["Role"]["Arn"]
    iam.attach_role_policy(
        RoleName=exec_role_name,
        PolicyArn="arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
    )

    # 2. Task Role (for Secrets Manager, S3, Bedrock, Lambda, Cognito)
    task_role_name = "dqMiddlewareTaskRole"
    try:
        task_arn = iam.get_role(RoleName=task_role_name)["Role"]["Arn"]
    except iam.exceptions.NoSuchEntityException:
        task_arn = iam.create_role(
            RoleName=task_role_name,
            AssumeRolePolicyDocument=trust_policy,
        )["Role"]["Arn"]

    inline_policy = json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Action": [
                "secretsmanager:*",
                "s3:*",
                "bedrock:*",
                "lambda:InvokeFunction",
                "cognito-idp:*"
            ],
            "Resource": "*"
        }]
    })
    iam.put_role_policy(
        RoleName=task_role_name,
        PolicyName="dqMiddlewarePermissions",
        PolicyDocument=inline_policy,
    )

    # 3. Ensure AWSServiceRoleForECS service-linked role exists (required on first ECS use)
    try:
        iam.create_service_linked_role(AWSServiceName="ecs.amazonaws.com")
        print("   [OK] Created ECS service-linked role")
    except Exception:
        pass

    return exec_arn, task_arn


def ensure_networking(ec2):
    subnets = [
        s["SubnetId"]
        for s in ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [VPC_ID]}])["Subnets"]
    ]
    if not subnets:
        raise RuntimeError(f"No subnets found in VPC {VPC_ID}")

    sg_name = "dq-middleware-ecs-sg"
    sgs = ec2.describe_security_groups(
        Filters=[
            {"Name": "vpc-id", "Values": [VPC_ID]},
            {"Name": "group-name", "Values": [sg_name]},
        ]
    )["SecurityGroups"]

    if sgs:
        sg_id = sgs[0]["GroupId"]
    else:
        sg_id = ec2.create_security_group(
            GroupName=sg_name,
            Description="Allow HTTP 8000 for DQ Middleware ECS Fargate",
            VpcId=VPC_ID,
        )["GroupId"]
        ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[{
                "IpProtocol": "tcp",
                "FromPort": 8000,
                "ToPort": 8000,
                "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "FastAPI public access"}],
            }],
        )

    # Ensure RDS security group allows port 5432 from ECS SG
    try:
        ec2.authorize_security_group_ingress(
            GroupId=RDS_SG_ID,
            IpPermissions=[{
                "IpProtocol": "tcp",
                "FromPort": 5432,
                "ToPort": 5432,
                "UserIdGroupPairs": [{"GroupId": sg_id}],
            }],
        )
    except Exception:
        pass  # Already authorized

    return subnets, sg_id


def deploy():
    iam = boto3.client("iam", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    ecs = boto3.client("ecs", region_name=REGION)
    logs = boto3.client("logs", region_name=REGION)

    print("1. Ensuring IAM roles & CloudWatch log group...")
    exec_arn, task_arn = ensure_iam_roles(iam)
    try:
        logs.create_log_group(logGroupName="/ecs/dq-middleware")
    except logs.exceptions.ResourceAlreadyExistsException:
        pass
    time.sleep(5)  # Allow IAM role propagation

    print("2. Ensuring VPC networking & security groups...")
    subnets, sg_id = ensure_networking(ec2)
    print(f"   [OK] Subnets: {subnets[:2]}, ECS SG: {sg_id}")

    print("3. Ensuring ECS Cluster...")
    ecs.create_cluster(clusterName=CLUSTER_NAME)

    print("4. Registering Fargate Task Definition...")
    env_keys = [
        "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD",
        "AWS_REGION", "S3_BUCKET_NAME", "COGNITO_USER_POOL_ID", "COGNITO_CLIENT_ID",
        "GROQ_API_KEY"
    ]
    env_vars = [{"name": k, "value": str(os.getenv(k, ""))} for k in env_keys if os.getenv(k)]
    env_vars.append({"name": "ENVIRONMENT", "value": "production"})
    env_vars.append({"name": "REQUIRE_AUTH", "value": "true"})
    env_vars.append({"name": "JWT_SECRET", "value": os.getenv("JWT_SECRET", "prod-dq-platform-secret-key-2026-x99")})

    td_resp = ecs.register_task_definition(
        family=TASK_FAMILY,
        networkMode="awsvpc",
        requiresCompatibilities=["FARGATE"],
        cpu="512",
        memory="1024",
        executionRoleArn=exec_arn,
        taskRoleArn=task_arn,
        containerDefinitions=[{
            "name": "dq-middleware",
            "image": IMAGE_URI,
            "essential": True,
            "portMappings": [{"containerPort": 8000, "protocol": "tcp"}],
            "environment": env_vars,
            "logConfiguration": {
                "logDriver": "awslogs",
                "options": {
                    "awslogs-group": "/ecs/dq-middleware",
                    "awslogs-region": REGION,
                    "awslogs-stream-prefix": "ecs",
                },
            },
        }],
    )
    td_arn = td_resp["taskDefinition"]["taskDefinitionArn"]
    print(f"   [OK] Registered: {td_arn}")

    print("5. Creating/Updating ECS Fargate Service...")
    existing = ecs.describe_services(cluster=CLUSTER_NAME, services=[SERVICE_NAME]).get("services", [])
    active_service = next((s for s in existing if s.get("status") == "ACTIVE"), None)

    net_cfg = {
        "awsvpcConfiguration": {
            "subnets": subnets[:2],
            "securityGroups": [sg_id],
            "assignPublicIp": "ENABLED",
        }
    }

    if active_service:
        ecs.update_service(
            cluster=CLUSTER_NAME,
            service=SERVICE_NAME,
            taskDefinition=td_arn,
            forceNewDeployment=True,
            networkConfiguration=net_cfg,
        )
        print("   [OK] Updated existing ECS service (forceNewDeployment=True)")
    else:
        ecs.create_service(
            cluster=CLUSTER_NAME,
            serviceName=SERVICE_NAME,
            taskDefinition=td_arn,
            desiredCount=1,
            launchType="FARGATE",
            networkConfiguration=net_cfg,
        )
        print("   [OK] Created new ECS Fargate service")

    print("6. Waiting for new Fargate task to enter RUNNING state...")
    public_ip = None
    for _ in range(36):
        tasks = ecs.list_tasks(cluster=CLUSTER_NAME, serviceName=SERVICE_NAME, desiredStatus="RUNNING").get("taskArns", [])
        if tasks:
            descs = ecs.describe_tasks(cluster=CLUSTER_NAME, tasks=tasks)["tasks"]
            desc = next((d for d in descs if d.get("taskDefinitionArn") == td_arn and d.get("lastStatus") == "RUNNING"), None)
            if desc:
                eni_id = next(
                    (
                        d["value"]
                        for att in desc.get("attachments", [])
                        for d in att.get("details", [])
                        if d["name"] == "networkInterfaceId"
                    ),
                    None,
                )
                if eni_id:
                    ni = ec2.describe_network_interfaces(NetworkInterfaceIds=[eni_id])["NetworkInterfaces"][0]
                    public_ip = ni.get("Association", {}).get("PublicIp")
                    if public_ip:
                        break
        time.sleep(5)

    if not public_ip:
        raise RuntimeError("ECS task did not expose a Public IP within timeout.")

    url = f"http://{public_ip}:8000"
    print(f"\n   [OK] ECS Middleware Live URL: {url}")

    # Sync API Gateway HTTPS Proxy integration URI with current ECS task IP
    try:
        apigw = boto3.client("apigatewayv2", region_name=REGION)
        apis = apigw.get_apis().get("Items", [])
        proxy_api = next((a for a in apis if a["Name"] == "dq-middleware-https-proxy"), None)
        if proxy_api:
            api_id = proxy_api["ApiId"]
            for integ in apigw.get_integrations(ApiId=api_id).get("Items", []):
                old_uri = integ.get("IntegrationUri", "")
                new_uri = f"{url}/{{proxy}}" if "{proxy}" in old_uri else f"{url}/"
                if old_uri != new_uri:
                    apigw.update_integration(
                        ApiId=api_id,
                        IntegrationId=integ["IntegrationId"],
                        IntegrationUri=new_uri,
                    )
            print(f"   [OK] Synced HTTPS Proxy: {proxy_api['ApiEndpoint']}")
    except Exception as e:
        print(f"   [WARN] Could not sync API Gateway proxy: {e}")

    # Verify /health endpoint
    for _ in range(10):
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=5) as resp:
                body = resp.read().decode("utf-8")
                print(f"   [OK] Health Check Passed: {body}")
                break
        except Exception:
            time.sleep(3)


if __name__ == "__main__":
    deploy()
