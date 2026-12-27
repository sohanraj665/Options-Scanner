"""Exchange data-source adapters.

One independent sub-package per *data source* (not per display venue):

* ``app.adapters.bybit``       - Bybit public v5 API (feeds CoinSwitch / Shark / CoinDCX views)
* ``app.adapters.delta_india`` - Delta Exchange India public API

Adapters must not import each other or anything from ``app.analytics``; they only
produce normalised objects defined in ``app.adapters.base``.
"""
