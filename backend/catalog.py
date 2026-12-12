"""Versioned, curated care references; never actuator settings."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Light = Literal['low', 'bright_indirect', 'direct_sun']


class Species(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    name: str
    scientific_name: str
    aliases: list[str]
    temperature_c: tuple[float, float]
    temperature_note: str
    light: list[Light]
    light_note: str
    watering_need: Literal['low', 'moderate']
    watering_trigger: Literal['top_dry', 'dry']
    watering_note: str
    growing_medium: str
    tips: list[str]
    source_urls: list[str] = Field(min_length=1)
    reviewed_on: str = '2026-12-06'
    revision: str = '2026-12-06.1'


def plant(**data) -> Species:
    return Species(**data)


CATALOG = [
    plant(id='pothos', name='黃金葛', scientific_name='Epipremnum aureum',
          aliases=['綠蘿', 'pothos'], temperature_c=(18, 30),
          temperature_note='室內栽培參考範圍，避免冷風與熱源。',
          light=['bright_indirect', 'low'], light_note='明亮散射光較佳，低光下生長較慢。',
          watering_need='moderate', watering_trigger='top_dry',
          watering_note='表層約 2 公分乾燥後再檢查是否需水，勿讓根部長期泡水。',
          growing_medium='排水良好的室內盆栽介質', tips=['避免夏季烈日直射。', '擦拭葉片灰塵。'],
          source_urls=['https://www.rhs.org.uk/plants/epipremnum/growing-guide',
                       'https://www.rhs.org.uk/plants/epipremnum']),
    plant(id='snake-plant', name='虎尾蘭', scientific_name='Dracaena trifasciata',
          aliases=['Sansevieria trifasciata', 'snake plant'], temperature_c=(15, 24),
          temperature_note='一般室內生長參考範圍，不是致死溫度界線。',
          light=['bright_indirect', 'low', 'direct_sun'], light_note='適應明亮至較低光環境。',
          watering_need='low', watering_trigger='dry',
          watering_note='耐旱，待介質乾燥再澆，避免頻繁補水。',
          growing_medium='排水良好的仙人掌／多肉介質', tips=['低光或生長緩慢時減少澆水。'],
          source_urls=['https://www.rhs.org.uk/plants/sansevieria/growing-guide']),
    plant(id='peace-lily', name='白鶴芋', scientific_name='Spathiphyllum wallisii',
          aliases=['白掌', 'peace lily'], temperature_c=(12, 24),
          temperature_note='RHS 一般室內栽培範圍，各品種需求可能不同。',
          light=['bright_indirect'], light_note='明亮散射光有利開花，避免夏季直射。',
          watering_need='moderate', watering_trigger='top_dry',
          watering_note='表層數公分乾燥時檢查補水，勿持續積水。',
          growing_medium='保水但排水良好的盆栽介質', tips=['避免冷風及過度乾燥的空氣。'],
          source_urls=['https://www.rhs.org.uk/plants/peace-lilies/how-to-grow-peace-lilies']),
    plant(id='jade-plant', name='玉樹', scientific_name='Crassula ovata',
          aliases=['翡翠木', 'jade plant'], temperature_c=(18, 24),
          temperature_note='日間室溫參考範圍，夜間可較涼，勿低於 10°C。',
          light=['bright_indirect'], light_note='明亮光線較佳，強烈日照需留意葉片曬傷。',
          watering_need='low', watering_trigger='dry',
          watering_note='介質乾透才澆透，生長緩慢時拉長間隔。',
          growing_medium='排水良好的多肉介質', tips=['避免長期潮濕造成根部腐爛。'],
          source_urls=['https://www.rhs.org.uk/shows-events/rhs-urban-show/houseplant-profiles/houseplants-for-sunlight']),
    plant(id='aloe-vera', name='蘆薈', scientific_name='Aloe vera',
          aliases=['aloe'], temperature_c=(13, 27),
          temperature_note='溫暖環境參考範圍，避免霜凍。',
          light=['bright_indirect', 'direct_sun'], light_note='光線充足、通風良好，避免長期陰暗。',
          watering_need='low', watering_trigger='dry',
          watering_note='介質乾透後澆透，避免少量而頻繁澆水。',
          growing_medium='排水良好的仙人掌／多肉介質', tips=['不需向葉心頻繁噴水。'],
          source_urls=['https://www.rhs.org.uk/shows-events/rhs-urban-show/houseplant-profiles/houseplants-for-sunlight',
                       'https://www.rhs.org.uk/plants/aloe']),
]
BY_ID = {p.id: p for p in CATALOG}
assert len(BY_ID) == len(CATALOG), 'Duplicate plant IDs'
