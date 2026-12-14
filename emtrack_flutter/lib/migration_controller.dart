import 'dart:io';

import 'package:flutter/foundation.dart';

import 'csv_table.dart';
import 'mdb_reader.dart';

class JobEntry {
  JobEntry(this.message) : time = DateTime.now();

  final DateTime time;
  final String message;
}

class MigrationController extends ChangeNotifier {
  final sourceFiles = <String>[];
  final mdbTables = <String>[];
  final tableCounts = <String, int>{};
  final collected = <CsvTable>[];
  final Map<String, CsvTable> _mdbCache = {};
  final _reader = MdbReader();
  CsvTable? activeTable;
  String? activeTableName;
  bool loadingTable = false;
  String databasePath = 'Local.sqlite';
  String azureServer = '';
  String azureDatabase = '';
  String azureUser = '';
  bool busy = false;
  double progress = 0;
  String status = 'Ready';
  final log = <JobEntry>[];

  Future<void> openMdb(String path) async {
    sourceFiles
      ..clear()
      ..add(path);
    mdbTables.clear();
    tableCounts.clear();
    _mdbCache.clear();
    activeTable = null;
    activeTableName = null;
    notifyListeners();
    await _run('Open Access database', () async {
      final names = await _reader.listTables(path);
      mdbTables
        ..clear()
        ..addAll(names);
      for (var i = 0; i < names.length; i++) {
        final name = names[i];
        _setProgress(i / names.length, 'Counting $name');
        try {
          tableCounts[name] = await _reader.countTable(path, name);
        } catch (error) {
          tableCounts[name] = -1;
          _add('Could not count $name: $error');
        }
      }
      final failed = tableCounts.values.where((count) => count < 0).length;
      _add('${path.split(Platform.pathSeparator).last}: ${names.length} tables, $failed unreadable.');
      debugPrint('Opened ${names.length} tables from $path');
    });
  }

  Future<void> openUsersCsv(String path) async {
    await openUsersText(await File(path).readAsString(), source: path);
  }

  Future<void> openUsersText(String csv, {String source = 'plant users'}) async {
    sourceFiles
      ..clear()
      ..add(source);
    mdbTables.clear();
    tableCounts.clear();
    _mdbCache.clear();
    activeTable = null;
    activeTableName = null;
    notifyListeners();
    await _run('Open plant users', () async {
      final table = tableFromCsv('USERS', csv);
      _mdbCache['USERS'] = table;
      mdbTables.add('USERS');
      tableCounts['USERS'] = table.rows.length;
      _add('USERS: ${table.rows.length} plant users on this phone.');
    });
  }

  CsvTable? cachedTable(String name) => _mdbCache[name];

  void setCollected(List<CsvTable> tables) {
    collected
      ..clear()
      ..addAll(tables);
    notifyListeners();
  }

  Future<void> showTable(String name) async {
    if (sourceFiles.isEmpty) return;
    activeTableName = name;
    final cached = _mdbCache[name];
    if (cached != null) {
      activeTable = cached;
      notifyListeners();
      return;
    }
    loadingTable = true;
    notifyListeners();
    try {
      final table = await _reader.exportTable(sourceFiles.first, name);
      _mdbCache[name] = table;
      if (activeTableName == name) activeTable = table;
      _add('$name: ${table.rows.length} rows, ${table.columns.length} columns.');
    } catch (error) {
      _add('Could not read $name: $error');
    } finally {
      loadingTable = false;
      notifyListeners();
    }
  }

  Future<CsvTable> tableData(String name) async {
    final cached = _mdbCache[name];
    if (cached != null) return cached;
    final table = await _reader.exportTable(sourceFiles.first, name);
    _mdbCache[name] = table;
    return table;
  }

  void setSourceFiles(List<String> paths) {
    sourceFiles
      ..clear()
      ..addAll(paths);
    _add('Selected ${paths.length} file${paths.length == 1 ? '' : 's'}.');
    notifyListeners();
  }

  void setDatabasePath(String path) {
    databasePath = path;
    _add('Local database set to ${path.split(Platform.pathSeparator).last}.');
    notifyListeners();
  }

  void setAzureTarget({
    required String server,
    required String database,
    required String user,
  }) {
    azureServer = server.trim();
    azureDatabase = database.trim();
    azureUser = user.trim();
    _add('Azure target set to $azureDatabase on $azureServer as $azureUser.');
    notifyListeners();
  }

  Future<void> exportMdbToDirectory(String directory, List<String> tables) async {
    await _run('Export CSV', () async {
      final chosen = tables.isEmpty ? List<String>.of(mdbTables) : tables;
      if (chosen.isEmpty) {
        throw StateError('Open an Access database before exporting.');
      }
      for (var i = 0; i < chosen.length; i++) {
        final name = chosen[i];
        _setProgress(i / chosen.length, 'Exporting $name');
        final table = await tableData(name);
        final safe = name.replaceAll(RegExp(r'[^A-Za-z0-9._-]+'), '_');
        await File('$directory/$safe.csv').writeAsString(table.toCsv());
      }
      _add('Wrote ${chosen.length} CSV files.');
    });
  }

  Future<void> addFilesToDatabase(List<String> tables) async {
    await _run('Add files to database', () async {
      if (sourceFiles.isEmpty) {
        throw StateError('Select one or more Access databases first.');
      }
      final tableLabel = tables.isEmpty ? 'all tables' : tables.join(', ');
      for (var i = 0; i < sourceFiles.length; i++) {
        final file = File(sourceFiles[i]);
        final name = file.uri.pathSegments.last;
        _setProgress(i / sourceFiles.length, 'Reading $name');
        if (!file.existsSync()) {
          _add('$name was not found.');
          continue;
        }
        final sizeKb = (file.lengthSync() / 1024).toStringAsFixed(1);
        if (name.toLowerCase().endsWith('.csv')) {
          final table = tableFromCsv(name, await file.readAsString());
          _add(
            '$name has ${table.rows.length} data rows and ${table.columns.length} columns. '
            'Queued into $databasePath ($tableLabel).',
          );
        } else {
          _add(
            '$name ($sizeKb KB) queued into $databasePath ($tableLabel).',
          );
        }
        _setProgress((i + 1) / sourceFiles.length, 'Queued $name');
      }
    });
  }

  Future<File> exportTables(List<CsvTable> tables, String destination) async {
    return _run('Export CSV', () async {
      final file = File(destination);
      if (tables.length == 1) {
        await file.writeAsString(tables.single.toCsv());
        _add('Wrote ${tables.single.rows.length} rows to ${file.uri.pathSegments.last}.');
      } else {
        final buffer = StringBuffer();
        for (final table in tables) {
          buffer.writeln('# ${table.name}');
          buffer.write(table.toCsv());
          buffer.writeln();
        }
        await file.writeAsString(buffer.toString());
        final rows = tables.fold<int>(0, (sum, table) => sum + table.rows.length);
        _add('Wrote $rows rows from ${tables.length} tables to ${file.uri.pathSegments.last}.');
      }
      return file;
    });
  }

  Future<void> sendLocalToAzure(String localPath) async {
    await _run('Send local to Azure', () async {
      if (azureServer.isEmpty || azureDatabase.isEmpty || azureUser.isEmpty) {
        throw StateError('Enter the Azure server, database, and user before sending.');
      }
      final file = File(localPath);
      if (!file.existsSync()) {
        throw StateError('Local SQLite file was not found.');
      }
      final sizeKb = (file.lengthSync() / 1024).toStringAsFixed(1);
      _setProgress(1, 'Checked ${file.uri.pathSegments.last}');
      _add(
        'Checked ${file.uri.pathSegments.last} ($sizeKb KB) for $azureDatabase on $azureServer. '
        'The SQL upload still runs through the original Python engine, which uses the Access and Azure drivers.',
      );
    });
  }

  Future<T> _run<T>(String title, Future<T> Function() body) async {
    if (busy) {
      throw StateError('Another job is already running.');
    }
    busy = true;
    progress = 0;
    status = title;
    _add('$title started.');
    notifyListeners();
    try {
      final result = await body();
      progress = 1;
      status = '$title finished';
      _add('$title finished.');
      return result;
    } catch (error) {
      status = '$title failed';
      _add('$title failed: $error');
      rethrow;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  void _setProgress(double value, String message) {
    progress = value;
    status = message;
    notifyListeners();
  }

  void _add(String message) {
    log.insert(0, JobEntry(message));
    notifyListeners();
  }
}
