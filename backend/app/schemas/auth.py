from typing import Literal

from pydantic import BaseModel


class AuthMeResponse(BaseModel):
    user_id: str
    email: str
    auth_mode: Literal["iap", "local_bypass"]
