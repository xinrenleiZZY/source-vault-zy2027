"""One-time Fernet/plaintext -> AES-GCM VM credential migration."""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.vm import VirtualMachine
from app.services.vm_credentials import (
    decrypt_password,
    encrypt_password,
    is_aesgcm,
)


async def migrate() -> int:
    changed = 0
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(VirtualMachine).where(
                    (VirtualMachine.password.isnot(None))
                    | (VirtualMachine.password_cipher.isnot(None))
                )
            )
        ).scalars().all()
        for vm in rows:
            if vm.password_cipher:
                if is_aesgcm(vm.password_cipher):
                    # Verify the existing value before declaring it migrated.
                    decrypt_password(vm.password_cipher)
                    continue
                plain = decrypt_password(vm.password_cipher)
            else:
                plain = decrypt_password(vm.password)
            vm.password_cipher = encrypt_password(plain) if plain else None
            vm.password_key_version = os.getenv("VM_CREDENTIAL_KEY_VERSION", "v1") if plain else None
            vm.password_updated_at = datetime.now(timezone.utc)
            vm.password = None
            changed += 1
        await db.commit()
    return changed


if __name__ == "__main__":
    print(f"migrated vm credentials: {asyncio.run(migrate())}")

