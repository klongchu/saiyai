from __future__ import annotations

from datetime import timedelta

from app.config import settings


def create_livekit_token(
    *,
    room_name: str,
    participant_identity: str,
    participant_name: str,
) -> str | None:
    """Mint a LiveKit participant JWT token if livekit-api & credentials are available."""
    if not settings.livekit_api_key or not settings.livekit_api_secret:
        return None
    try:
        from livekit.api import AccessToken, VideoGrants

        token = (
            AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
            .with_identity(participant_identity)
            .with_name(participant_name)
            .with_ttl(timedelta(hours=4))
            .with_grants(
                VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                )
            )
        )
        return token.to_jwt()
    except Exception:
        return None
