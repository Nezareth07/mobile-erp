from enum import Enum

from pydantic import BaseModel
from pydantic import Field
from pydantic import SecretStr

from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict

class Environment(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing" 
    PRODUCTION = "production"


class ApplicationConfig(BaseModel):
    name: str = "MobileERP"
    version: str = "0.1.0"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = True


class DatabaseConfig(BaseModel):
    url: str
    echo: bool = False


class SecurityConfig(BaseModel):
    secret_key: SecretStr
    algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)
    refresh_token_expire_days: int = Field(default=7, gt=0)


class APIConfig(BaseModel):
    prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=list)


class BusinessConfig(BaseModel):
    """Datos del negocio que se imprimen en el comprobante de venta.

    Todo es opcional salvo el nombre: un campo vacio simplemente no se
    imprime."""

    name: str = "MobileERP"
    tax_id: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    receipt_footer: str | None = None
    # Nombre exacto de la impresora en Windows (p. ej. "XPOS T86LR"). Si se
    # configura, el comprobante se envia directo a ella en ESC/POS; si se
    # deja vacio, el frontend usa la ventana de impresion del navegador.
    printer_name: str | None = None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    application: ApplicationConfig = ApplicationConfig()

    database: DatabaseConfig

    security: SecurityConfig

    api: APIConfig = APIConfig()

    business: BusinessConfig = BusinessConfig()


settings = Settings()