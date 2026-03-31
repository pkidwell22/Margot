"""Configuration management for Margot backend."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, ValidationInfo
from typing import Literal
import logging


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)

    # Environment
    environment: Literal["development", "production", "test"] = "development"

    # OpenRouter Configuration
    openrouter_api_key: str = ""
    openrouter_site_url: str = "https://margot.app"
    openrouter_app_name: str = "Margot AI Assistant"

    # Firecrawl Configuration
    firecrawl_api_key: str = ""

    # Brave Search Configuration
    brave_search_api_key: str = ""
    brave_search_enabled: bool = False  # Kill switch — falls back to Firecrawl when False

    # GitHub Configuration
    github_token: str = ""

    # Google Cloud Configuration - Marketing (GA4, GSC, GMC) - default path
    google_client_secret_path: str = ""  # Set GOOGLE_CLIENT_SECRET_PATH in .env

    # Google Cloud Multi-Connection Configuration
    encryption_key: str = ""  # 32-byte Fernet encryption key for storing OAuth tokens
    default_user_id: str = "default-user"  # Default user ID for migration
    google_client_secret_path_2: str = ""  # Set GOOGLE_CLIENT_SECRET_PATH_2 in .env – Productivity (Gmail, Drive, Sheets)

    # ElevenLabs TTS Configuration
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_model: str = "eleven_turbo_v2_5"
    elevenlabs_api_url: str = "https://api.elevenlabs.io/v1"

    # PostgreSQL Database Configuration
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "margot"
    postgres_user: str = "margot"
    postgres_password: str = "margot_dev_password"

    # OpenAI Configuration (for embeddings)
    openai_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    # Model Configuration (loaded from .env, these are fallback defaults)
    coordinator_model: str = "x-ai/grok-4.1-fast"  # Main orchestrator via OpenRouter - Grok 4.1 Fast (2M context, reasoning-enabled)
    writer_model: str = "gpt-oss-120b"  # Writing model via OpenRouter
    fast_model: str = "gpt-4o-mini"  # Fast queries via OpenRouter
    browser_model: str = "google/gemini-3-flash-preview"  # Browser loop/planner default (BYOK via OpenRouter)
    browser_model_fallback: str = (
        "google/gemini-2.5-flash"  # Browser fallback if primary model errors
    )
    browser_vision_model: str = (
        "anthropic/claude-sonnet-4-20250514"  # Vision assist model for browser flows
    )

    # Google AI Studio Configuration (for image generation)
    google_ai_studio_api_key: str = ""
    image_model: str = "gemini-3-pro-image-preview"
    image_default_resolution: str = "2K"
    image_enable_search_grounding: bool = True

    # Anthropic Configuration (Computer Use)
    # Accessed via os.getenv() in browser_control/ and mac_control/, not via settings object
    anthropic_api_key: str = ""

    # Generation Defaults
    default_temperature: float = 0.3  # Lower = more deterministic tool calling
    default_max_tokens: int = 4096

    # Model-agnostic coordinator (Phase 1)
    coordinator_default_model: str = ""  # Empty = use coordinator_model (backward compat)
    memory_extraction_model: str = ""  # Empty = use coordinator model
    coordinator_allow_experimental: bool = False  # Gate experimental models from catalog listing

    # Phase 2: Coordinator resilience
    coordinator_fallback_enabled: bool = True  # Kill switch for fallback behavior

    # Research state backend ("memory" or future "redis")
    research_state_backend: str = "memory"

    # Runtime registry retention (in-memory maps)
    runtime_registry_max_entries: int = 500
    runtime_registry_ttl_hours: int = 24
    upload_registry_max_entries: int = 1000
    upload_registry_ttl_hours: int = 24

    # Deep Research V2 registry retention
    deep_v2_registry_max_entries: int = 500
    deep_v2_registry_ttl_hours: int = 24
    deep_v2_max_buffered_events: int = 200

    # SSE queue backpressure
    sse_queue_maxsize: int = 200

    # Context token cache bounds
    context_token_cache_maxsize: int = 20000

    # Interactive reasoning traces
    emit_trace_events: bool = True

    # Periodic maintenance (opt-in)
    enable_periodic_maintenance: bool = False
    periodic_maintenance_interval_seconds: int = 600

    # Server Configuration
    debug: bool = False
    debug_verbose: bool = (
        False  # Enable verbose print() to console (disable in production)
    )
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Knowledge Source APIs (Deep Research V2)
    pubmed_api_key: str = ""  # Optional, increases rate limit from 3/s to 10/s

    # CORS Settings
    # Development: Allow all localhost/127.0.0.1 ports for easier dev workflow
    # Production: Should be restricted to specific origins
    cors_origins: list[str] = [
        # Tauri dev server (changes ports sometimes)
        "http://localhost:1420",
        "http://localhost:1430",
        "http://localhost:1421",
        # Vite dev servers
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:1420",
        # Tauri production
        "tauri://localhost",
        "https://tauri.localhost",
    ]

    # Allow all localhost origins in development
    allow_all_localhost: bool = True  # Set to False in production

    # Reminder Worker Configuration
    # "off" = no worker, "colocated" = runs inside uvicorn, "dedicated" = external process only
    worker_mode: str = "off"
    worker_batch_size: int = 100
    worker_lease_seconds: int = 30

    # Task Executor Configuration
    task_executor_enabled: bool = False
    task_executor_batch_size: int = 5
    task_executor_lease_seconds: int = 300
    task_executor_max_daily_executions: int = 200

    # Shared coordinator iteration baseline (used by chat.py + task presets)
    coordinator_max_tool_iterations: int = 30

    # Task Executor V2 — hard safety caps
    task_executor_max_attempt_timeout_seconds: int = 3600
    task_executor_max_attempt_iterations: int = 300
    task_executor_hard_total_runtime_seconds: int = 86400  # 24h
    task_executor_lease_heartbeat_seconds: int = 15

    # APNs Configuration
    apns_enabled: bool = False
    apns_key_id: str = ""
    apns_team_id: str = ""
    apns_bundle_id: str = "com.mountainmeadowsystems.margot"
    apns_private_key_path: str = ""
    apns_environment: str = "sandbox"  # "sandbox" or "production"

    # Notification Orchestrator Feature Flags
    notification_orchestrator_enabled: bool = False
    dual_send_critical_enabled: bool = False

    # Deprecated heartbeat/watch flags retained as no-op env compatibility.
    heartbeat_enabled: bool = False
    heartbeat_user_id: str = ""
    heartbeat_interval_watches_enabled: bool = False
    heartbeat_coordinator_tools_enabled: bool = False

    admin_api_key: str = ""

    # Generated Skills (LOBSTER-04/05/06)
    enable_generated_skills: bool = False

    # Skills V2 Configuration
    # Enable unified skills framework with intelligent skill selection
    enable_skills_v2: bool = False  # Set to True to enable V2 skill selector
    skills_dir: str = "skills"  # Directory containing skill folders

    # Skills V2 Threshold Configuration
    # Skills with score >= high_threshold are auto-injected
    # Skills with score >= low_threshold (but < high) are advertised for read_skill
    # Skills with score < low_threshold are ignored
    skill_coordinator_high_threshold: int = 120
    skill_coordinator_low_threshold: int = 60
    skill_inject_budget_tokens: int = 3000  # Token budget for auto-injected skills

    # Context Launderer (CLO) — tool result processing before LLM context
    context_launderer_enabled: bool = True
    context_launderer_coordinator_enabled: bool = True
    context_launderer_task_executor_enabled: bool = True
    context_launderer_research_enabled: bool = True

    # DCR: Google Tool Runtime Configuration
    google_tool_runtime_mode: str = "direct"  # subprocess | direct | shadow
    google_tool_fallback_enabled: bool = (
        True  # per-tool fallback from direct to subprocess
    )
    google_tool_direct_allowlist: str = (
        ""  # comma-separated tools allowed in direct mode (empty = all)
    )
    google_tool_subprocess_forced: str = (
        ""  # comma-separated tools always forced to subprocess
    )
    google_tool_canary_enabled: bool = (
        False  # enable canary rollout (percentage-based direct mode)
    )
    google_tool_canary_percentage: int = (
        0  # 0-100, percentage of requests using direct mode
    )

    # LOBSTER2 Configuration (locked defaults per implementation contract)
    enable_unified_skill_runtime: bool = False
    enable_browser_self_healing: bool = False

    skills_policy_mode: Literal["monitor", "enforce"] = "monitor"
    browser_trace_enabled: bool = False
    browser_trace_output_dir: str = "./browser_traces"
    browser_trace_retention_days: int = 7
    max_recovery_attempts: int = 2
    enable_candidate_skill_promotion: bool = False
    enable_checkpoint_execution: bool = (
        False  # TEACH-007: checkpoint gates in ralph_loop
    )
    lobster2_artifacts_dir: str = "test-artifacts/lobster2"

    # Browser Use agent settings (BAR-002)
    browser_use_connection_strategy: str = "cdp_url"  # "cdp_url" or "system_chrome"
    browser_use_cdp_url: str = "http://localhost:9222"
    browser_use_headless: bool = False
    browser_use_use_vision: str = "auto"  # "auto", "true", "false"
    browser_use_max_steps: int = 75

    @field_validator(
        "openrouter_api_key",
        "firecrawl_api_key",
        "github_token",
        "elevenlabs_api_key",
        "openai_api_key",
    )
    @classmethod
    def validate_api_keys(cls, v: str, info: ValidationInfo) -> str:
        """Validate that API keys are present and warn if missing."""
        if not v or v.strip() == "":
            field_name = str(info.field_name or "unknown_field")
            logging.warning(
                f"[WARNING]  {field_name} is not set! "
                f"Set {field_name} in .env file for full functionality."
            )
            # Allow empty in development, but warn
        return v

    @field_validator("google_tool_runtime_mode")
    @classmethod
    def validate_runtime_mode(cls, v: str) -> str:
        valid = {"subprocess", "direct", "shadow"}
        if v not in valid:
            raise ValueError(
                f"google_tool_runtime_mode must be one of {valid}, got '{v}'"
            )
        return v

    @field_validator("default_max_tokens")
    @classmethod
    def validate_max_tokens(cls, v: int) -> int:
        """Validate max_tokens is within reasonable bounds."""
        if v < 1:
            raise ValueError("default_max_tokens must be >= 1")
        if v > 8192:
            logging.warning(
                f"[WARNING]  default_max_tokens ({v}) exceeds typical model limits (8192). "
                "This may cause errors with some models."
            )
        return v


settings = Settings()

# Startup validation: warn about empty secret paths
if not settings.google_client_secret_path:
    logging.warning(
        "[CONFIG] GOOGLE_CLIENT_SECRET_PATH is not set. "
        "Google Cloud marketing tools (GA4, GSC, GMC) will not work."
    )
if not settings.google_client_secret_path_2:
    logging.warning(
        "[CONFIG] GOOGLE_CLIENT_SECRET_PATH_2 is not set. "
        "Google Cloud productivity tools (Gmail, Drive, Sheets) will not work."
    )
