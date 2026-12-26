"""Typed shape of config/*.yaml. Unknown keys and unsafe values are errors, so a typo cannot pass silently."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Loopback = Literal["127.0.0.1"]
RandomPort = Literal[0]  # a fixed port would let another program wait for the app on it


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())


class ServerConfig(Strict):
    host: Loopback
    port: RandomPort


class PostgresConfig(ServerConfig):
    version: Literal[16]


class LlmConfig(ServerConfig):
    release_dir: str
    ctx: int = Field(gt=0)
    temperature: float = Field(ge=0, le=2)
    timeout_s: int = Field(gt=0)
    max_regenerations: int = Field(ge=0, le=1)


class PathsConfig(Strict):
    # Not adjustable yet: any other value would be ignored, so it is refused.
    cases_output: Literal["%LOCALAPPDATA%/InvestigationAI/outputs"]
    db: Literal["%LOCALAPPDATA%/InvestigationAI/pgdata"]


class NetworkConfig(Strict):
    allow_outbound: Literal[False]


class AuthConfig(Strict):
    max_failed_logins: int = Field(ge=1, le=5)
    lockout_minutes: int = Field(ge=1, le=1440)
    min_password_length: int = Field(ge=8, le=64)


class AppConfig(Strict):
    version: int
    roles: list[Literal["io", "admin"]]
    server: ServerConfig
    postgres: PostgresConfig
    llm: LlmConfig
    paths: PathsConfig
    languages: list[Literal["ta", "en", "mixed"]]
    network: NetworkConfig
    session_timeout_minutes: int = Field(ge=1, le=480)
    auth: AuthConfig


class NightWindow(Strict):
    start_hour: int = Field(ge=0, le=23)
    end_hour: int = Field(ge=1, le=24)

    @model_validator(mode="after")
    def _ordered(self) -> "NightWindow":
        if self.end_hour <= self.start_hour:
            raise ValueError("end_hour must be after start_hour")
        return self


class Spike(Strict):
    sigma: float = Field(gt=0)


class RapidCreditDebit(Strict):
    minutes: int = Field(gt=0)
    ratio: float = Field(gt=0, le=1)


class RoundAmount(Strict):
    multiple: int = Field(gt=0)
    minimum: int = Field(ge=0)
    modes: list[str]


class CallBankMatch(Strict):
    window_minutes: int = Field(gt=0)
    large_credit: int = Field(ge=0)


class IpdrConfig(Strict):
    # An IP on its own can belong to thousands of subscribers (CGNAT), so this is not negotiable.
    resolve_by: tuple[Literal["ip"], Literal["port"], Literal["time"]]


class AnalysisConfig(Strict):
    version: int
    night_window: NightWindow
    spike: Spike
    rapid_credit_debit: RapidCreditDebit
    round_amount: RoundAmount
    call_bank_match: CallBankMatch
    ipdr: IpdrConfig
    display_tz: str
    top_n_default: int = Field(gt=0)


class ModelCandidate(Strict):
    id: str
    tier: Literal["cpu", "gpu8"]
    note: str = ""


class ModelsConfig(Strict):
    candidates: list[ModelCandidate]
    selected: str | None


class Settings(Strict):
    app: AppConfig
    analysis: AnalysisConfig
    models: ModelsConfig
