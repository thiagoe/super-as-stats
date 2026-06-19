from pydantic import BaseModel


class ListenerCreate(BaseModel):
    name: str
    protocol: str
    bind_host: str = "0.0.0.0"
    port: int
    enabled: bool = True
    change_reason: str | None = None


class ListenerResponse(BaseModel):
    id: int
    collector_listener_id: int
    name: str = ""
    protocol: str
    bind_host: str
    port: int
    enabled: bool
    valid_to: str | None = None

    @classmethod
    def from_model(cls, model):
        name = ""
        if hasattr(model, "listener") and model.listener:
            name = model.listener.name
        elif hasattr(model, "name"):
            name = model.name
        return cls(
            id=model.id,
            collector_listener_id=model.collector_listener_id,
            name=name,
            protocol=model.protocol,
            bind_host=model.bind_host,
            port=model.port,
            enabled=model.enabled,
            valid_to=model.valid_to.isoformat() if model.valid_to else None,
        )
