import logging
import logging.config
import logging.handlers
from pathlib import Path

# Always resolve logs/ relative to this file's project root
LOGS_DIR = Path(__file__).parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)

LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format" : "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        }
    },
    "handlers": {
        "console": {
            "class"    : "logging.StreamHandler",
            "formatter": "standard",
            "stream"   : "ext://sys.stdout",
        },
        "app_file": {
            "class"      : "logging.handlers.RotatingFileHandler",
            "formatter"  : "standard",
            "filename"   : str(LOGS_DIR / "app.log"),
            "maxBytes"   : 10 * 1024 * 1024,
            "backupCount": 5,
            "encoding"   : "utf-8",
        },
        "ingestion_file": {
            "class"      : "logging.handlers.RotatingFileHandler",
            "formatter"  : "standard",
            "filename"   : str(LOGS_DIR / "ingestion.log"),
            "maxBytes"   : 10 * 1024 * 1024,
            "backupCount": 7,
            "encoding"   : "utf-8",
        },
        "cleaning_file": {
            "class"      : "logging.handlers.RotatingFileHandler",
            "formatter"  : "standard",
            "filename"   : str(LOGS_DIR / "cleaning.log"),
            "maxBytes"   : 10 * 1024 * 1024,
            "backupCount": 7,
            "encoding"   : "utf-8",
        },
        "nlp_file": {
            "class"      : "logging.handlers.RotatingFileHandler",
            "formatter"  : "standard",
            "filename"   : str(LOGS_DIR / "nlp.log"),
            "maxBytes"   : 10 * 1024 * 1024,
            "backupCount": 7,
            "encoding"   : "utf-8",
        },
    },
    "loggers": {
        "ingestion": {
            "handlers"  : ["console", "ingestion_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "automation": {
            "handlers"  : ["console", "ingestion_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "transformation": {
            "handlers"  : ["console", "cleaning_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "transformation.entity_extractor": {
            "handlers"  : ["console", "nlp_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "transformation.keyword_extractor": {
            "handlers"  : ["console", "nlp_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "transformation.sentiment": {
            "handlers"  : ["console", "nlp_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "transformation.enrich_news": {
            "handlers"  : ["console", "nlp_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
        "analytics": {
            "handlers"  : ["console", "app_file"],
            "level"     : "INFO",
            "propagate" : False,
        },
    },
    "root": {
        "level"   : "INFO",
        "handlers": ["console", "app_file"],
    },
}


def setup_logging(level: str = "INFO") -> None:
    LOGGING_CONFIG["root"]["level"] = level.upper()
    logging.config.dictConfig(LOGGING_CONFIG)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
