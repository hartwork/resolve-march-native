# Copyright (C) 2025 Sebastian Pipping <sebastian@pipping.org>
# Licensed under GPL v2 or later

import os
import subprocess

from resolve_march_native._clang.parser import HashHashHashOutputParser
from resolve_march_native.environment import enforce_c_locale
from resolve_march_native.messenger import announce_command, announce_flags


class Engine:
    def __init__(self, clang_command: str, debug: bool):
        self._clang_command = clang_command
        self._debug = debug

    @staticmethod
    def _extract_triple_from_flags(flag_set: set[str]) -> str | None:
        expected_prefix = '-triple '
        matches = [f[len(expected_prefix):] for f in flag_set
                   if f.startswith(expected_prefix)]
        return matches[-1] if matches else None

    @classmethod
    def _arch_flag_name(cls, flag_set: set[str]) -> str:
        triple = cls._extract_triple_from_flags(flag_set)
        if triple is not None and triple.startswith(('aarch64', 'arm64')):
            return '-mcpu'
        return '-march'

    def _extract_arch_from_flags(self, march_native_flag_set: set[str]) -> str:
        expected_prefix = '-target-cpu '
        return [f[len(expected_prefix):] for f in march_native_flag_set
                if f.startswith(expected_prefix)][-1]

    def _get_flag_set(self, extra_argv) -> set[str]:
        argv = [self._clang_command, '-E', *extra_argv, '-###', '-']
        env = os.environ.copy()
        enforce_c_locale(env)
        if self._debug:
            announce_command(argv)
        p = subprocess.run(argv,
                           stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE,
                           env=env)
        p.check_returncode()
        flags = HashHashHashOutputParser(p.stderr.splitlines()).extract_flags()
        flags = list(flags)[1:-1]  # drop the first (= clang command) and last (filename "-")
        if self._debug:
            announce_flags(flags)
        return set(flags)

    def _get_march_native_flag_set(self) -> set[str]:
        try:
            flag_set = self._get_flag_set(["-march=native"])
        except subprocess.CalledProcessError:
            return self._get_flag_set(["-mcpu=native"])
        if self._arch_flag_name(flag_set) == '-mcpu':
            return self._get_flag_set(["-mcpu=native"])
        return flag_set

    def _get_march_explicit_flag_set(self, arch: str, arch_flag_name: str = '-march') -> set[str]:
        return self._get_flag_set([f"{arch_flag_name}={arch}"])

    @staticmethod
    def _translate_driver_to_frontend(flag: str) -> str:
        return ' '.join(f'-Xclang {v}' for v in flag.split(' '))

    def _resolve(self, march_native_flag_set: set[str], march_explicit_flag_set: set[str],
                 arch: str, options, arch_flag_name: str = '-march') -> set[str]:
        reduced_set = march_native_flag_set - march_explicit_flag_set
        if not options.keep_minus_features:
            for minus_feature_arg in [a for a in reduced_set if a.startswith('-target-feature -')]:
                reduced_set.remove(minus_feature_arg)
        reduced_set = {self._translate_driver_to_frontend(f) for f in reduced_set}
        reduced_set.add(f'{arch_flag_name}={arch}')
        return reduced_set

    def run(self, options) -> set[str]:
        march_native_flag_set = self._get_march_native_flag_set()
        arch_flag_name = self._arch_flag_name(march_native_flag_set)
        arch = self._extract_arch_from_flags(march_native_flag_set)
        march_explicit_flag_set = self._get_march_explicit_flag_set(arch, arch_flag_name)
        return self._resolve(march_native_flag_set, march_explicit_flag_set, arch, options,
                             arch_flag_name=arch_flag_name)
