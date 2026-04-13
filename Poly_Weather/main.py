"""
Poly_Weather — Dual-strategy Polymarket weather betting bot.
Insurance Premium (Lloyd's Model) + Value Betting (Contrarian).

Starts in SIMULATION_MODE by default. Set SIMULATION_MODE=False in settings to go live.
"""
import sys
import signal
import logging
from datetime import datetime, timezone

from config import settings
from data.database import init_database
from data.pnl_tracker import snapshot_pnl, get_daily_report
from strategy.trade_executor import TradeExecutor
from alerts.telegram_bot import send_daily_report as tg_daily_report, set_executor, start_command_listener

logger = logging.getLogger("poly_weather")


def setup_logging():
    level = getattr(logging, settings.LOG_LEVEL, logging.INFO)
    fmt = "%(asctime)s %(name)-20s %(levelname)-7s %(message)s"
    logging.basicConfig(
        level=level,
        format=fmt,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("poly_weather.log"),
        ],
    )


def create_executor() -> TradeExecutor:
    """Create executor with appropriate client (live or paper)."""
    if settings.SIMULATION_MODE:
        from simulation.paper_trader import PaperTradingClient
        client = PaperTradingClient(starting_balance=settings.TOTAL_BUDGET_USDC)
        logger.info("=== SIMULATION MODE ===")
    else:
        from core.clob_client import TradingClient
        client = TradingClient()
        logger.info("=== LIVE TRADING MODE ===")

    bankroll = settings.TOTAL_BUDGET_USDC
    if not settings.SIMULATION_MODE:
        try:
            bankroll = client.get_usdc_balance()
            logger.info(f"Wallet balance: ${bankroll:.2f}")
        except Exception as e:
            logger.warning(f"Could not fetch balance: {e}, using configured budget")

    return TradeExecutor(client, bankroll)


def main():
    setup_logging()
    logger.info("Poly_Weather starting...")

    init_database()
    executor = create_executor()

    # APScheduler for recurring jobs
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BlockingScheduler()

    # Weather scan: every 5 minutes
    scheduler.add_job(
        executor.scan_and_trade,
        IntervalTrigger(minutes=settings.INSURANCE_SCAN_INTERVAL_MINUTES),
        id="weather_scan",
        name="Weather Market Scan",
        max_instances=1,
        misfire_grace_time=60,
    )

    # Forecast recheck: every 4 hours
    scheduler.add_job(
        executor.check_forecasts,
        IntervalTrigger(hours=settings.FORECAST_RECHECK_HOURS),
        id="forecast_recheck",
        name="Forecast Recheck",
        max_instances=1,
    )

    # Resolution checker: every 10 minutes
    scheduler.add_job(
        executor.check_resolutions,
        IntervalTrigger(minutes=10),
        id="resolution_check",
        name="Resolution Check",
        max_instances=1,
    )

    # PnL snapshot: every 15 minutes
    def pnl_snapshot():
        from risk.drawdown_guard import update_bankroll as update_guard_bankroll
        balance = executor.bankroll
        if not settings.SIMULATION_MODE and executor.trading_client:
            try:
                balance = executor.trading_client.get_usdc_balance()
                executor.update_bankroll(balance)
            except Exception:
                pass
        update_guard_bankroll(balance)
        snapshot_pnl(balance)

    scheduler.add_job(
        pnl_snapshot,
        IntervalTrigger(minutes=15),
        id="pnl_snapshot",
        name="PnL Snapshot",
    )

    # Daily report: 9 PM ET
    def daily_report():
        report = get_daily_report()
        logger.info(f"\n{report}")
        tg_daily_report(report)

    scheduler.add_job(
        daily_report,
        CronTrigger(hour=21, minute=0, timezone="US/Eastern"),
        id="daily_report",
        name="Daily Report",
    )

    # Graceful shutdown
    def shutdown(signum, frame):
        logger.info("Shutting down...")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Start Telegram command listener
    set_executor(executor)
    start_command_listener()

    # Run initial scan immediately
    logger.info("Running initial scan...")
    try:
        executor.scan_and_trade()
    except Exception as e:
        logger.error(f"Initial scan failed: {e}")

    status = executor.get_status()
    logger.info(
        f"Status: {status['mode']} | Bankroll: ${status['bankroll']:.2f} | "
        f"Value: {status['value_positions']} pos | Deployed: ${status.get('value_deployed', 0):.2f}"
    )

    logger.info(
        f"Scheduler starting: scan every {settings.INSURANCE_SCAN_INTERVAL_MINUTES}m, "
        f"recheck every {settings.FORECAST_RECHECK_HOURS}h, daily report at 9 PM ET"
    )
    scheduler.start()


if __name__ == "__main__":
    main()
