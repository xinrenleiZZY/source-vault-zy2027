from .settings import *
from .store_mapping import STORE_MAPPING, get_store_info

import config.store_mapping as _store_mapping

# 允许 config.json 的 sync_stores 覆盖默认同步店铺范围
if SYNC_STORES_OVERRIDE:
    _store_mapping.SYNC_STORES = list(SYNC_STORES_OVERRIDE)
