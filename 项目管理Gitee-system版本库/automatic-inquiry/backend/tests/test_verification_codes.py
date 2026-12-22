import asyncio

import pytest

from app import verification_codes


def test_verification_code_is_one_time_and_account_scoped():
    reference, delivered = verification_codes.put_code("no2", "578860")
    assert reference.startswith("vc_")
    assert delivered is False
    assert "578860" not in reference
    assert verification_codes.consume_code(reference, "no2") == "578860"
    with pytest.raises(ValueError, match="不存在或已过期"):
        verification_codes.consume_code(reference, "no2")


def test_verification_code_rejects_wrong_account():
    reference, _ = verification_codes.put_code("no2", "123456")
    with pytest.raises(ValueError, match="账户不匹配"):
        verification_codes.consume_code(reference, "no3")


@pytest.mark.asyncio
async def test_bootstrap_waiter_receives_code_reference():
    task = asyncio.create_task(verification_codes.wait_for_code("no2", 2))
    await asyncio.sleep(0)
    reference, delivered = verification_codes.put_code("no2", "654321")

    assert delivered is True
    assert await task == reference
    assert verification_codes.consume_code(reference, "no2") == "654321"

