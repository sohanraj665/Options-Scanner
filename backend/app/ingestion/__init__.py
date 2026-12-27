"""Market-data ingestion: runs adapters, persists snapshots, publishes to Redis.

Kept separate from ``app.analytics`` - ingestion never computes arbitrage, and
analytics never talks to exchanges. Implemented in the market-data phase.
"""
