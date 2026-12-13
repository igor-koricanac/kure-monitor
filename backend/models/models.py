from pydantic import BaseModel
from typing import List, Optional, Dict, Any


class ContainerStatus(BaseModel):
    name: str
    ready: bool
    restart_count: int
    image: str
    state: str
    reason: Optional[str] = None
    message: Optional[str] = None
    exit_code: Optional[int] = None


class PodEvent(BaseModel):
    type: str
    reason: str
    message: str
    timestamp: Optional[str] = None


class ContainerLogEntry(BaseModel):
    """Single log capture (either previous or current instance) for a container."""

    data: str  # base64-encoded gzipped text
    original_size: int = 0
    lines: int = 0
    truncated: bool = False


class ContainerFailureLogs(BaseModel):
    """Log captures for a single container."""

    previous: Optional[ContainerLogEntry] = None
    current: Optional[ContainerLogEntry] = None
    error: Optional[str] = None  # e.g. "no_previous_instance", "permission_denied"


class FailureLogsPayload(BaseModel):
    """Payload sent by the agent with captured container logs."""

    version: int = 1
    encoding: str = "gzip+base64"
    containers: Dict[str, ContainerFailureLogs] = {}


class PodFailureCreate(BaseModel):
    pod_name: str
    namespace: str
    node_name: Optional[str] = None
    phase: str
    creation_timestamp: str
    failure_reason: str
    failure_message: Optional[str] = None
    container_statuses: List[ContainerStatus] = []
    events: List[PodEvent] = []
    logs: str = ""
    manifest: str = ""
    failure_logs: Optional[FailureLogsPayload] = None


class PodFailureReport(PodFailureCreate):
    pass


class PodFailureResponse(PodFailureReport):
    id: Optional[int] = None
    solution: Optional[str] = ""
    timestamp: str
    dismissed: bool = False
    status: str = "new"  # new, resolved
    resolved_at: Optional[str] = None
    resolution_note: Optional[str] = None
    logs_captured: bool = False
    log_aware_solution: Optional[str] = None
    log_aware_solution_generated_at: Optional[str] = None
    # Which auto-generated solution path was used on ingest:
    # "quick" = rule-based/LLM quick solution populated (default)
    # "log_aware" = log-aware solution auto-generated; frontend should show
    # it first and the quick solution requires a manual retry.
    auto_solution_mode: str = "quick"
    is_new_failure: bool = True


class SecurityFinding(BaseModel):
    resource_type: str  # e.g., "Pod", "Deployment", "Service"
    resource_name: str
    namespace: str
    severity: str  # "critical", "high", "medium", "low"
    category: str  # e.g., "Security", "Compliance", "Best Practice"
    title: str
    description: str
    remediation: str
    timestamp: str
    manifest: str = ""


class SecurityFindingReport(SecurityFinding):
    pass


class SecurityFindingResponse(SecurityFinding):
    id: Optional[int] = None
    dismissed: bool = False


# AI Advice models
#
# Wire-shape for findings emitted by the proactive AI Advice subsystem
# (see :mod:`services.advice`). The internal dataclass that detectors
# emit is :class:`services.advice.findings.Finding`; use
# ``Finding.to_wire()`` to obtain one of these.
class AdviceFinding(BaseModel):
    detector_id: str  # stable slug, e.g. "deployment-should-be-daemonset"
    severity: str  # "info" | "low" | "medium" | "high"
    category: str  # e.g. "workload-pattern", "scaling", "scheduling"
    title: str
    summary: str
    resource_kind: str  # e.g. "Deployment", "StatefulSet"
    resource_name: str
    namespace: str
    evidence: Dict[str, Any]
    recommended_change: str
    confidence: float
    explanation: Optional[str] = None


# Admin models
class ExcludedNamespace(BaseModel):
    namespace: str
    created_at: Optional[str] = None


class ExcludedNamespaceResponse(ExcludedNamespace):
    id: Optional[int] = None


class ExcludedPod(BaseModel):
    pod_name: str
    created_at: Optional[str] = None


class ExcludedPodResponse(ExcludedPod):
    id: Optional[int] = None


class ExcludedRule(BaseModel):
    rule_title: str
    namespace: Optional[str] = None  # None = global, "ns-name" = per-namespace
    created_at: Optional[str] = None


class ExcludedRuleResponse(ExcludedRule):
    id: Optional[int] = None


class TrustedRegistry(BaseModel):
    registry: str
    created_at: Optional[str] = None


class TrustedRegistryResponse(TrustedRegistry):
    id: Optional[int] = None


# Notification models
class NotificationSettingCreate(BaseModel):
    provider: str
    enabled: bool = False
    config: Dict[str, Any]


class NotificationSettingResponse(BaseModel):
    id: Optional[int] = None
    provider: str
    enabled: bool = False
    config: Dict[str, Any]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


# ChatOps models
class ChatOpsMessageRecord(BaseModel):
    """Tracks the mapping between a pod failure and its chat notification message,
    so we can post threaded replies when the user clicks 'Troubleshoot'."""

    id: Optional[int] = None
    pod_failure_id: int
    provider: str  # "slack" or "teams"
    channel_id: str  # Slack channel ID or Teams conversation ID
    message_id: str  # Slack message_ts or Teams message ID
    created_at: Optional[str] = None


# LLM Configuration models
class LLMConfigCreate(BaseModel):
    provider: str
    api_key: str
    model: Optional[str] = None
    base_url: Optional[str] = None
    reasoning_effort: Optional[str] = None
    proxy_url: Optional[str] = None
    tls_verify: Optional[bool] = True
    config_id: Optional[int] = None


class LLMConfigResponse(BaseModel):
    id: Optional[int] = None
    provider: str
    model: Optional[str] = None
    configured: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class LLMConfigStatus(BaseModel):
    configured: bool = False
    provider: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    source: Optional[str] = None  # "database"


class LLMConfigItemCreate(BaseModel):
    name: str
    provider: str
    api_key: str
    model: Optional[str] = None
    base_url: Optional[str] = None
    reasoning_effort: Optional[str] = None
    proxy_url: Optional[str] = None
    tls_verify: Optional[bool] = True
    is_default: Optional[bool] = False


class LLMConfigItemUpdate(BaseModel):
    name: Optional[str] = None
    provider: Optional[str] = None
    api_key: Optional[str] = None  # None or empty means keep existing encrypted key
    model: Optional[str] = None
    base_url: Optional[str] = None
    reasoning_effort: Optional[str] = None
    proxy_url: Optional[str] = None
    tls_verify: Optional[bool] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class LLMConfigItemResponse(BaseModel):
    id: int
    name: str
    provider: str
    model: Optional[str] = None
    base_url: Optional[str] = None
    reasoning_effort: Optional[str] = None
    proxy_url: Optional[str] = None
    tls_verify: bool = True
    is_default: bool
    is_active: bool
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class LLMConfigsListResponse(BaseModel):
    configs: List[LLMConfigItemResponse]
    default_config_id: Optional[int] = None


class LLMAvailableItem(BaseModel):
    id: int
    name: str
    provider: str
    model: Optional[str] = None
    is_default: bool


class LLMCustomInstructionsUpdate(BaseModel):
    instructions: str


class LLMCustomInstructionsResponse(BaseModel):
    instructions: str
    updated_at: Optional[str] = None


# Mirror Pod models
class MirrorDeployRequest(BaseModel):
    ttl_seconds: Optional[int] = None  # Uses admin default if omitted
    manifest: Optional[str] = (
        None  # Pre-edited manifest; skips AI generation when provided
    )


class MirrorPreviewResponse(BaseModel):
    fixed_manifest: str
    explanation: str
    is_fallback: bool


class MirrorDeployResponse(BaseModel):
    mirror_id: str
    mirror_pod_name: str
    namespace: str
    status: str
    ttl_seconds: int
    created_at: str
    fixed_manifest: Optional[str] = None
    explanation: Optional[str] = None


class MirrorStatusResponse(BaseModel):
    mirror_id: str
    mirror_pod_name: str
    namespace: str
    phase: str
    conditions: List[Dict[str, Any]] = []
    events: List[Dict[str, Any]] = []
    created_at: str
    expires_at: str


class MirrorActiveItem(BaseModel):
    mirror_id: str
    mirror_pod_name: str
    namespace: str
    source_pod_name: str
    pod_failure_id: int
    phase: Optional[str] = None
    ttl_seconds: int
    created_at: str
    expires_at: str


class MirrorTTLSetting(BaseModel):
    seconds: int


# Diagram (topology) models
class DiagramNode(BaseModel):
    id: str
    kind: str
    name: str
    namespace: str
    group: Optional[str] = None
    status: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class DiagramEdge(BaseModel):
    source: str
    target: str
    type: str


class DiagramGroup(BaseModel):
    id: str
    label: str
    node_ids: List[str]


class DiagramResponse(BaseModel):
    scope: str
    root_id: Optional[str] = None
    nodes: List[DiagramNode]
    edges: List[DiagramEdge]
    groups: List[DiagramGroup] = []
