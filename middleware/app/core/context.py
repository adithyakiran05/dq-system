from contextvars import ContextVar
from typing import Optional

current_tenant_var: ContextVar[str] = ContextVar("current_tenant", default="default")

def get_current_tenant() -> str:
    """Returns the current tenant ID in the asynchronous execution context."""
    return current_tenant_var.get()

def set_current_tenant(tenant_id: str):
    """Sets the tenant ID in the current execution context."""
    return current_tenant_var.set(tenant_id or "default")

def reset_current_tenant(token):
    """Resets the tenant ID in the current context."""
    current_tenant_var.reset(token)

