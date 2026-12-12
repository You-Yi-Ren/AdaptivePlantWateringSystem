"""Explainable advisory rules for container plants, with optional weight estimates."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.catalog import Light, Species


class CultivationInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    species_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=80)
    pot_diameter_cm: float | None = Field(default=None, gt=0, le=200, allow_inf_nan=False)
    has_drainage: bool = Field(default=True, strict=True)
    planted_at: date | None = None


class Cultivation(CultivationInput):
    device_id: str
    updated_at: str


class AdviceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    temperature_c: float | None = Field(default=None, ge=-20, le=60, allow_inf_nan=False)
    light: Light | None = None
    substrate_state: Literal['unknown', 'wet', 'top_dry', 'dry'] = 'unknown'
    has_drainage: bool = Field(default=True, strict=True)
    current_pot_weight_g: float | None = Field(default=None, gt=0, le=100000, allow_inf_nan=False)
    drained_reference_weight_g: float | None = Field(default=None, gt=0, le=100000, allow_inf_nan=False)

    @model_validator(mode='after')
    def paired_weights(self):
        if (self.current_pot_weight_g is None) != (self.drained_reference_weight_g is None):
            raise ValueError('Provide both current and drained reference pot weights')
        return self


class Advice(BaseModel):
    species_id: str
    catalog_revision: str
    action: Literal['check_substrate', 'wait', 'consider_watering', 'fix_drainage', 'refill_tank', 'pump_running']
    estimated_water_ml: float | None
    estimate_basis: str
    messages: list[str]
    missing_inputs: list[str]
    source_urls: list[str]
    automatic_control: Literal[False] = False


def advise(plant: Species, data: AdviceInput) -> Advice:
    messages = [plant.watering_note]
    missing = []
    action = 'check_substrate'
    amount = None
    basis = ('僅供人工照護參考，不是泵浦命令。固定毫升數取決於盆器、介質與根系；'
             '盆重法假設同一盆器、介質、植株且重量差主要來自水分（約 1 g ≈ 1 mL）。'
             '換盆或植株明顯成長後須重新量測參考重量。')
    if data.temperature_c is None:
        missing.append('temperature_c')
    else:
        low, high = plant.temperature_c
        if data.temperature_c < low:
            messages.append(f'溫度低於參考範圍 {low:g}–{high:g}°C，調整位置並觀察生長。')
        elif data.temperature_c > high:
            messages.append(f'溫度高於參考範圍 {low:g}–{high:g}°C，改善通風並避開熱源。')
    if data.light is None:
        missing.append('light')
    elif data.light not in plant.light:
        messages.append('目前光照與圖鑑建議不同：' + plant.light_note)
    if not data.has_drainage:
        action = 'fix_drainage'
        messages.append('先改善排水，暫不估算補水量。')
    elif data.substrate_state == 'unknown':
        missing.append('substrate_state')
        messages.append('先人工檢查介質乾濕，未校正的感測百分比不能直接當物種門檻。')
    elif data.substrate_state == 'wet' or (plant.watering_trigger == 'dry' and data.substrate_state == 'top_dry'):
        action = 'wait'
        messages.append('尚未符合此植物的乾燥條件，先等待再檢查。')
    else:
        action = 'consider_watering'
        messages.append('可考慮人工緩慢澆水，確認排水並倒掉托盤積水。')
        if data.current_pot_weight_g is None:
            missing.extend(['current_pot_weight_g', 'drained_reference_weight_g'])
            messages.append('未提供盆重校正，無法可靠估算毫升數。')
        else:
            amount = round(max(0, data.drained_reference_weight_g - data.current_pot_weight_g), 1)
            if amount == 0:
                action = 'check_substrate'
                amount = None
                messages.append('目前重量不低於參考重量，與乾燥觀察不一致，請重新檢查。')
            else:
                messages.append('估算值是恢復參考盆重的水分差，分次人工補水並復秤，不保證最佳水量。')
    return Advice(species_id=plant.id, catalog_revision=plant.revision, action=action,
                  estimated_water_ml=amount, estimate_basis=basis, messages=messages,
                  missing_inputs=missing, source_urls=plant.source_urls)
