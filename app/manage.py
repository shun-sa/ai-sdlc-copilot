#!/usr/bin/env python
# trace: ADDR-007
"""MiniCommerce の Django 管理コマンドの入口（app/ が作業ディレクトリ）。"""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
