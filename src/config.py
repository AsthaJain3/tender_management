"""Configuration management for GEM Tender Search Tool"""

import os
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv(override=True)


class LLMProvider(str, Enum):
    """Supported LLM providers"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    BROWSER_USE = "browser_use"


class BrowserConfig(BaseModel):
    """Browser configuration settings"""
    headless: bool = Field(default=True, description="Run browser in headless mode")
    timeout: int = Field(default=60, ge=10, le=300, description="Browser timeout in seconds")
    user_data_dir: Optional[str] = Field(default=None, description="Browser profile directory")
    use_cloud: bool = Field(default=False, description="Use Browser Use cloud service")
    cloud_profile_id: Optional[str] = Field(default=None, description="Cloud browser profile ID")
    cloud_proxy_country_code: Optional[str] = Field(default="in", description="Proxy country code")


class LLMConfig(BaseModel):
    """LLM configuration settings"""
    provider: LLMProvider = Field(default=LLMProvider.OPENAI)
    model: str = Field(default="gpt-4o-mini", description="Model name")
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    api_key: Optional[str] = Field(default=None, description="API key for LLM provider")


class GEMConfig(BaseModel):
    """GEM website configuration"""
    bids_url: str = Field(default="https://bidplus.gem.gov.in/all-bids")
    base_url: str = Field(default="https://gem.gov.in")
    search_timeout: int = Field(default=30, description="Search operation timeout")


class AppConfig(BaseModel):
    """Main application configuration"""
    browser: BrowserConfig = Field(default_factory=BrowserConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    gem: GEMConfig = Field(default_factory=GEMConfig)
    log_level: str = Field(default="INFO")

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Load configuration from environment variables"""
        # LLM Configuration - Default to Browser Use if no API key provided
        provider_str = os.getenv("LLM_PROVIDER", "browser_use").lower()
        provider = LLMProvider(provider_str) if provider_str in [p.value for p in LLMProvider] else LLMProvider.BROWSER_USE
        
        llm_config = LLMConfig(
            provider=provider,
            model=os.getenv(
                f"{provider_str.upper()}_MODEL",
                "gpt-4o-mini" if provider == LLMProvider.OPENAI else "claude-sonnet-4-0"
            ),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.0")),
            api_key=os.getenv(f"{provider_str.upper()}_API_KEY")
        )

        # Browser Configuration
        browser_config = BrowserConfig(
            headless=os.getenv("BROWSER_HEADLESS", "true").lower() == "true",
            timeout=int(os.getenv("BROWSER_TIMEOUT", "60")),
            user_data_dir=os.getenv("BROWSER_USER_DATA_DIR"),
            use_cloud=os.getenv("BROWSER_USE_CLOUD", "false").lower() == "true",
            cloud_profile_id=os.getenv("BROWSER_USE_CLOUD_PROFILE_ID"),
            cloud_proxy_country_code=os.getenv("BROWSER_USE_CLOUD_PROXY", "in")
        )

        # GEM Configuration
        gem_config = GEMConfig(
            bids_url=os.getenv("GEM_BIDS_URL", "https://bidplus.gem.gov.in/all-bids"),
            base_url=os.getenv("GEM_BASE_URL", "https://gem.gov.in"),
            search_timeout=int(os.getenv("GEM_SEARCH_TIMEOUT", "30"))
        )

        return cls(
            browser=browser_config,
            llm=llm_config,
            gem=gem_config,
            log_level=os.getenv("LOG_LEVEL", "INFO")
        )


# Global configuration instance
config = AppConfig.from_env()

