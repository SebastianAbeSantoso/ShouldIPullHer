from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    id: str
    name: str
    source: HttpUrl


class Character(Record):
    attribute: str
    character_class: str
    rarity: int = Field(ge=1, le=5)
    profile: str


class Skill(Record):
    character_id: str
    kind: str
    note: str


class Psyche(Record):
    character_id: str
    level: int = Field(ge=1, le=6)
    note: str


class Motive(Record):
    character_class: str
    rarity: int = Field(ge=1, le=5)
    stat_level: int = Field(gt=0)
    hp: int = Field(gt=0)
    atk: int = Field(gt=0)
    substat: str
    passive: str
    effect: str
    attunements: list[str] = Field(min_length=5, max_length=5)
