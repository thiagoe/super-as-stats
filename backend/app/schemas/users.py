from pydantic import BaseModel, EmailStr


class UserCreate(BaseModel):
    name: str
    username: str
    email: EmailStr
    password: str
    role: str = "leitura"
    is_active: bool = True


class UserUpdate(BaseModel):
    name: str | None = None
    username: str | None = None
    email: EmailStr | None = None
    role: str | None = None
    is_active: bool | None = None


class UserResetPassword(BaseModel):
    password: str


class UserResponse(BaseModel):
    id: int
    name: str
    username: str
    email: str
    role: str
    is_active: bool

    @classmethod
    def from_model(cls, model):
        return cls(
            id=model.id,
            name=model.name,
            username=model.username,
            email=model.email,
            role=model.role,
            is_active=model.is_active,
        )
