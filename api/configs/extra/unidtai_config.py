from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class UnidtaiConfig(BaseSettings):
    """
    Configuration settings for Unidtai
    """

    UNIDTAI_BASE_API: Optional[str] = Field(
        description="Base API for Unidtai",
        default="http://127.0.0.1:18805",
    )

    UNIDTAI_CLIENT_ID: Optional[str] = Field(
        description="Client ID for Unidtai",
        default="aiagent",
    )

    UNIDTAI_CLIENT_SECRET: Optional[str] = Field(
        description="Client secret for Unidtai",
        default="2a1422efdcc34fbda4b27b68df8a0ed7",
    )

