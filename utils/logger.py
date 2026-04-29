import json
import logging
import datetime

LOG_STORE = []
MAX_LOGS = 50


def _build_log_record(record):
    log_record = {
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "level": record.levelname,
        "message": record.getMessage()
    }

    # Adding expected structured metadata if it exists on the record
    if hasattr(record, "request_id"):
        log_record["request_id"] = record.request_id
    if hasattr(record, "pqc_mode"):
        log_record["pqc_mode"] = record.pqc_mode
    if hasattr(record, "kem_algorithm"):
        log_record["kem_algorithm"] = record.kem_algorithm
    if hasattr(record, "encrypted_payload_size"):
        log_record["encrypted_payload_size"] = record.encrypted_payload_size
    if hasattr(record, "response_status"):
        log_record["response_status"] = record.response_status

    return log_record


def append_log(log_record):
    LOG_STORE.append(log_record)
    del LOG_STORE[:-MAX_LOGS]


def get_logs(limit=20):
    return LOG_STORE[-limit:]


class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = _build_log_record(record)
        if hasattr(record, "request_id"):
            append_log(log_record)
        return json.dumps(log_record)

def get_logger(name):
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        sh = logging.StreamHandler()
        sh.setFormatter(JsonFormatter())
        logger.addHandler(sh)
    return logger
