import json
import os
import urllib.request
import urllib.error
import boto3

bedrock_client = boto3.client('bedrock-agent-runtime', region_name=os.environ.get('AWS_REGION', 'us-east-1'))

def lambda_handler(event, context):
    print("Executing DQ Autonomous Agent Trigger...")
    try:
        # Extract tenant_id and optional table_name from event
        body_data = {}
        if isinstance(event.get('body'), str):
            try:
                body_data = json.loads(event['body'])
            except Exception:
                body_data = {}
        elif isinstance(event.get('body'), dict):
            body_data = event['body']
        elif isinstance(event, dict):
            body_data = event

        headers = event.get('headers') or {}
        tenant_id = body_data.get('tenant_id') or headers.get('X-Tenant-ID') or 'default'
        table_name = body_data.get('table_name')

        agent_url = os.environ.get("AGENT_URL")
        agent_arn = os.environ.get("AGENT_ARN")

        # Route 1: Direct HTTP trigger to Containerized Agent (ECS / App Runner)
        if agent_url:
            payload = json.dumps({
                "action": "generate_rules",
                "tenant_id": tenant_id,
                "table_name": table_name
            }).encode('utf-8')
            req = urllib.request.Request(
                f"{agent_url.rstrip('/')}/invocations",
                data=payload,
                headers={"Content-Type": "application/json", "X-Tenant-ID": tenant_id}
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                parsed_response = json.loads(resp.read().decode('utf-8'))
        
        # Route 2: AWS Bedrock Agent Runtime
        elif agent_arn:
            response = bedrock_client.invoke_agent_runtime(
                agentRuntimeArn=agent_arn,
                payload=json.dumps({
                    "action": "generate_rules",
                    "tenant_id": tenant_id,
                    "table_name": table_name
                })
            )
            parsed_response = json.loads(response['response'].read())
        else:
            raise ValueError("Neither AGENT_URL nor AGENT_ARN environment variable is configured.")

        return {
            "statusCode": 200,
            "headers": {
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "OPTIONS,POST,GET",
                "Access-Control-Allow-Headers": "Content-Type,X-Tenant-ID"
            },
            "body": json.dumps({
                "status": "success",
                "tenant_id": tenant_id,
                "agent_response": parsed_response
            })
        }
    except Exception as e:
        print(f"Error triggering DQ Agent: {e}")
        return {
            "statusCode": 500,
            "headers": {
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "OPTIONS,POST,GET",
                "Access-Control-Allow-Headers": "Content-Type,X-Tenant-ID"
            },
            "body": json.dumps({"status": "error", "message": str(e)})
        }
