"""CLI language selection shared by both entry points."""
import argparse

from classes.i18n import set_language, tr


def add_language_option(parser):
    parser.add_argument("--lang", choices=("ru", "en"), help=tr("Язык текущего запуска (ru, en)"))


def apply_language_option():
    # Build argparse's localized help only after the current override is known.
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    add_language_option(parser)
    args, _ = parser.parse_known_args()
    if args.lang:
        set_language(args.lang, persist=False)
