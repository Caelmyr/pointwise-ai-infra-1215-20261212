"""Public experiment and shard receipt entry points."""

from rankgate.intake.normalize import (normalize_config, normalize_receipt,
                                       model_presence, receipt_inventory,
                                       receipt_delta, receipt_key,
                                       receipt_summary)


def configure(raw):
    return normalize_config(raw)


def receive(raw, config):
    return normalize_receipt(raw, config)


def record_key(receipt):
    return receipt_key(receipt)


def summarize(receipt):
    return receipt_summary(receipt)


def inventory(receipts, config):
    return receipt_inventory(receipts, config)


def models(receipts):
    return model_presence(receipts)


def delta(previous, current):
    return receipt_delta(previous, current)
