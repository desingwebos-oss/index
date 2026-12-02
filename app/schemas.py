"""Esquemas Pydantic v2 para validación estricta de entradas y respuestas."""

from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


TipoFiscal = Literal["con_factura", "sin_factura"]
TipoMovimiento = Literal["entrada_compra", "salida_venta", "ajuste_positivo", "ajuste_negativo"]


class ProductoCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    nombre: str = Field(..., min_length=2, max_length=180)
    descripcion: str = Field(default="", max_length=500)
    categoria_interna: str = Field(default="General", max_length=80)
    clave_prod_serv: str = Field(..., min_length=6, max_length=8)
    clave_unidad: str = Field(..., min_length=2, max_length=5)
    precio_venta: float = Field(..., ge=0)
    ubicacion: str = Field(default="Almacén General", max_length=80)
    stock_minimo: float = Field(default=5, ge=0)
    qr_token: Optional[str] = Field(default=None, max_length=64)
    costo_inicial: Optional[float] = Field(default=None, ge=0)


class MovimientoCreate(BaseModel):
    producto_id: str = Field(..., min_length=32, max_length=40)
    tipo_movimiento: TipoMovimiento
    tipo_fiscal: TipoFiscal = "sin_factura"
    cantidad: float = Field(..., gt=0)
    precio_unitario: float = Field(default=0, ge=0)
    costo_unitario: float = Field(default=0, ge=0)
    folio_fiscal_uuid: str = Field(default="", max_length=36)
    serie_folio: str = Field(default="", max_length=40)
    requiere_factura_venta: bool = False
    forzar_venta_sin_factura: bool = False
    es_credito: bool = False
    cliente_id: Optional[str] = None
    proveedor_id: Optional[str] = None
    notas: str = Field(default="", max_length=400)

    @model_validator(mode="after")
    def validate_business_rules(self) -> "MovimientoCreate":
        if self.tipo_movimiento == "entrada_compra" and self.tipo_fiscal == "con_factura":
            if len(self.folio_fiscal_uuid.strip()) < 8:
                raise ValueError("Las entradas con factura requieren capturar el Folio Fiscal / UUID.")
        if self.tipo_movimiento == "entrada_compra" and self.es_credito:
            if not self.proveedor_id:
                raise ValueError("Una compra a crédito requiere seleccionar un proveedor.")
            if self.costo_unitario <= 0:
                raise ValueError("Una compra a crédito requiere costo unitario mayor a cero.")
        if self.tipo_movimiento == "salida_venta" and self.es_credito and not self.cliente_id:
            raise ValueError("Una venta a crédito requiere seleccionar un cliente.")
        return self


class ClienteCreate(BaseModel):
    nombre_razon_social: str = Field(..., min_length=2, max_length=200)
    rfc: str = Field(default="XAXX010101000", min_length=12, max_length=13)
    regimen_fiscal: str = Field(default="616", max_length=5)
    codigo_postal: str = Field(default="", max_length=5)
    telefono: str = Field(default="", max_length=25)
    correo: str = Field(default="", max_length=120)
    limite_credito: float = Field(default=0, ge=0)
    dias_plazo: int = Field(default=15, ge=0, le=365)


class ProveedorCreate(BaseModel):
    nombre_razon_social: str = Field(..., min_length=2, max_length=200)
    rfc: str = Field(default="", max_length=13)
    telefono: str = Field(default="", max_length=25)
    correo: str = Field(default="", max_length=120)
    dias_plazo_default: int = Field(default=30, ge=0, le=365)


class AbonoCreate(BaseModel):
    monto: float = Field(..., gt=0)
    metodo_pago: str = Field(default="Transferencia", max_length=40)
    referencia: str = Field(default="", max_length=80)


class CuentaPorPagarManualCreate(BaseModel):
    proveedor_id: str = Field(..., min_length=32, max_length=40)
    tipo_fiscal: TipoFiscal
    folio_fiscal_uuid: str = Field(default="", max_length=36)
    monto_total: float = Field(..., gt=0)
    fecha_vencimiento: date

    @model_validator(mode="after")
    def validate_uuid(self) -> "CuentaPorPagarManualCreate":
        if self.tipo_fiscal == "con_factura" and len(self.folio_fiscal_uuid.strip()) < 8:
            raise ValueError("Las cuentas por pagar con factura requieren folio/UUID.")
        return self
