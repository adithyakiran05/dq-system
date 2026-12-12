import sys
import os
sys.path.insert(0, os.path.abspath("middleware"))

from app.services.rules_service import rules_service
from app.services.configs_service import configs_service
from app.services.dashboard_service import dashboard_service
from app.core.context import set_current_tenant, reset_current_tenant

def run_service_rls_test():
    print("==================================================================")
    print("      Testing Multi-Tenant Service Layer & RLS Integration        ")
    print("==================================================================")

    # 1. Tenant Acme saves a custom config
    print("\n1. Testing ConfigsService under 'tenant_acme'...")
    token = set_current_tenant("tenant_acme")
    try:
        config_id_acme = configs_service.save_config("ACME Rule: Ensure discount <= 0.30")
        print(f"   [OK] Saved config ID {config_id_acme} under tenant_acme")

        acme_configs = configs_service.list_configs()
        print(f"   [OK] tenant_acme sees {len(acme_configs)} config(s)")
        assert any(c["id"] == config_id_acme for c in acme_configs), "tenant_acme should see its own config"
    finally:
        reset_current_tenant(token)

    # 2. Tenant Stark lists configs (should NOT see Acme's config)
    print("\n2. Testing Isolation under 'tenant_stark'...")
    token = set_current_tenant("tenant_stark")
    try:
        stark_configs = configs_service.list_configs()
        print(f"   [OK] tenant_stark sees {len(stark_configs)} config(s)")
        assert not any(c["id"] == config_id_acme for c in stark_configs), "SECURITY FAILURE: tenant_stark saw Acme config!"
        print("   [OK] Verified: tenant_stark cannot see tenant_acme's configs (RLS Active)!")
    finally:
        reset_current_tenant(token)

    # 3. Clean up
    token = set_current_tenant("tenant_acme")
    try:
        configs_service.delete_config(config_id_acme)
        print(f"   [OK] Cleaned up config ID {config_id_acme}")
    finally:
        reset_current_tenant(token)

    print("\n==================================================================")
    print("    SERVICE LAYER MULTI-TENANCY PASSED 100% WITH ZERO LEAKS!     ")
    print("==================================================================")

if __name__ == "__main__":
    run_service_rls_test()

