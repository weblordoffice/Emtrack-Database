import 'dart:convert';
import 'dart:io';

import 'csv_table.dart';

class MdbReader {
  Future<List<String>> listTables(String databasePath) async {
    final result = await _run('mdb-tables', ['-1', databasePath]);
    return result
        .split('\n')
        .map((line) => line.trim())
        .where((line) => line.isNotEmpty)
        .toList();
  }

  Future<int> countTable(String databasePath, String table) async {
    final result = await _run('mdb-count', [databasePath, table]);
    return int.tryParse(result.trim()) ?? 0;
  }

  Future<CsvTable> exportTable(String databasePath, String table) async {
    final csv = await _run('mdb-export', [databasePath, table]);
    return tableFromCsv(table, csv);
  }

  Future<String> _run(String tool, List<String> args) async {
    final executable = _toolPath(tool);
    if (executable == null) {
      throw StateError('mdbtools is not installed. Install it with: brew install mdbtools');
    }
    final result = await Process.run(executable, args, stdoutEncoding: null, stderrEncoding: utf8);
    final stderr = (result.stderr as String?)?.trim() ?? '';
    if (result.exitCode != 0) {
      throw StateError(stderr.isEmpty ? '$tool failed' : stderr);
    }
    return _decode(result.stdout as List<int>);
  }

  String? _toolPath(String tool) {
    for (final directory in ['/opt/homebrew/bin', '/usr/local/bin', '/usr/bin']) {
      final candidate = File('$directory/$tool');
      if (candidate.existsSync()) return candidate.path;
    }
    return null;
  }

  String _decode(List<int> bytes) {
    try {
      return utf8.decode(bytes);
    } on FormatException {
      return latin1.decode(bytes);
    }
  }
}
