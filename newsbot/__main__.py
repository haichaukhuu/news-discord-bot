"""Run with: python -m newsbot"""

import logging
import sys

from .bot import NewsBot
from .config import ConfigError, load_config


def main() -> None:
    try:
        config = load_config()
    except ConfigError as exc:
        sys.exit(f"Config error: {exc}")
    bot = NewsBot(config)
    bot.run(config.token, log_level=logging.INFO, root_logger=True)


if __name__ == "__main__":
    main()
