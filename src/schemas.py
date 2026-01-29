from pydantic import BaseModel, Field, field_validator

class HurstResult(BaseModel):
    value: float = Field(default=0.5)
    regime: str = Field(default="RANDOM_WALK")

    @field_validator('value')
    @classmethod
    def validate_range(cls, v: float) -> float:
        # Clamps the value between 0 and 1 to prevent math outliers
        return round(max(0.0, min(1.0, v)), 3)

    @classmethod
    def get_regime(cls, v: float) -> str:
        if v > 0.60: return "STRONG_TREND"
        if v > 0.55: return "TRENDING"
        if v < 0.40: return "MEAN_REVERTING"
        return "RANDOM_WALK"