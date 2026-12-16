# trace: ADDR-011, FILE-001
"""管理コマンド load_initial_data（FR-060）。

    python manage.py load_initial_data seed/initial_data.json [--reset]

指定できる実行条件は定義ファイル1件と --reset だけ。それ以外は E-060-01 とし、失敗の監査ログを記録して終了する。
終了コードは成功0・失敗1。Web 画面・Web API からこのコマンドを起動する手段は持たない（CMN-37）。
"""
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from operations import services

RESET_OPTION = "--reset"


class Command(BaseCommand):
    help = "定義ファイル（FILE-001）から初期データを一括投入する。--reset で監査ログ以外の全データを削除してから投入する。"
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("definition_file", nargs="?", help="定義ファイルのパス（例 seed/initial_data.json）")
        parser.add_argument(RESET_OPTION, action="store_true", dest="reset",
                            help="既存データ（監査ログを除く）を削除してから投入する（検証環境の初期化専用）")

    def run_from_argv(self, argv):
        """コマンドラインの指定を自前で判定し、誤りも E-060-01 として監査ログを記録する。"""
        arguments = argv[2:]
        files = [item for item in arguments if not item.startswith("-")]
        options = [item for item in arguments if item.startswith("-")]
        valid = len(files) == 1 and all(item == RESET_OPTION for item in options) and len(options) <= 1
        try:
            if valid:
                outcome = services.load_initial_data(files[0], reset=RESET_OPTION in options)
            else:
                outcome = services.reject_arguments()
            self.report(outcome)
        finally:
            connections.close_all()
        sys.exit(outcome.exit_code)

    def handle(self, *args, **options):
        definition_file = options.get("definition_file")
        if not definition_file:
            outcome = services.reject_arguments()
        else:
            outcome = services.load_initial_data(definition_file, reset=bool(options.get("reset")))
        self.report(outcome)
        if not outcome.success:
            raise CommandError(f"初期データ一括投入に失敗しました（{outcome.error_id}）。", returncode=1)

    def report(self, outcome):
        """結果を運用者へ示す（データ名・行番号・項目名・理由。項目の値は示さない）。"""
        if outcome.success:
            self.stdout.write(outcome.message)
            for key in services.COUNT_KEYS:
                self.stdout.write(f"  {services.COUNT_LABELS[key]}: {outcome.counts.get(key, 0)}件")
            return
        self.stderr.write(f"初期データ一括投入に失敗しました（{outcome.error_id}）。何も投入しませんでした。")
        self.stderr.write(outcome.message)
        for violation in outcome.violations:
            label = services.DATASET_LABELS.get(violation.dataset, violation.dataset)
            position = f"{violation.row}行目" if violation.row is not None else "-"
            self.stderr.write(f"  [{label}] {position} 項目 {violation.field}: {violation.reason}")
