import 'package:flutter/foundation.dart';

import 'backend_client.dart';
import 'csv_table.dart';
import 'mdb_reader.dart';
import 'platform_io.dart';
import 'web_download.dart';

class JobEntry {
  JobEntry(this.message) : time = DateTime.now();

  final DateTime time;
  final String message;
}

class JobOutputSummary {
  const JobOutputSummary({
    required this.kind,
    required this.title,
    required this.subtitle,
    this.successCount = 0,
    this.failedCount = 0,
    this.sizeLabel,
    this.downloadUrl,
    this.downloadName,
    this.downloadLabel,
    this.tables = const [],
    this.failed = const [],
    this.errorMessage,
  });

  final String kind;
  final String title;
  final String subtitle;
  final int successCount;
  final int failedCount;
  final String? sizeLabel;
  final String? downloadUrl;
  final String? downloadName;
  final String? downloadLabel;
  final List<BackendTableOutput> tables;
  final List<BackendFailedOutput> failed;
  final String? errorMessage;
}

class MigrationController extends ChangeNotifier {
  final sourceFiles = <String>[];
  final mdbTables = <String>[];
  final tableCounts = <String, int>{};
  final collected = <CsvTable>[];
  final Map<String, CsvTable> _mdbCache = {};
  final _reader = MdbReader();
  final backend = BackendClient();
  String? backendSessionId;
  bool backendConnected = false;
  CsvTable? activeTable;
  String? activeTableName;
  bool loadingTable = false;
  String databasePath = 'Local.sqlite';
  String azureServer = '';
  String azureDatabase = '';
  String azureUser = '';
  String azurePassword = '';
  bool azureConfigured = false;
  bool busy = false;
  double progress = 0;
  String status = 'Ready';
  JobOutputSummary? lastOutput;
  final log = <JobEntry>[];

  Future<void> connectBackendAndLoadDefault() async {
    try {
      final ok = await backend.isAvailable();
      backendConnected = ok;
      notifyListeners();
      if (!ok) return;
      final az = await backend.fetchAzureStatus();
      azureConfigured = az.configured;
      if (az.configured) {
        azureServer = az.server;
        azureDatabase = az.database;
      }
      final opened = await backend.openDefaultMdb();
      if (opened != null) {
        _applyBackendOpen(opened);
      } else {
        notifyListeners();
      }
    } catch (_) {
      backendConnected = false;
      notifyListeners();
    }
  }

  Future<bool> setBackendUrlAndConnect(String url) async {
    backend.setBaseUrl(url);
    await connectBackendAndLoadDefault();
    return backendConnected;
  }

  Future<void> uploadMdbBytes(String fileName, Uint8List bytes) async {
    await _run('Open $fileName', () async {
      _setProgress(0.2, 'Uploading $fileName...');
      final opened = await backend.uploadMdbBytes(fileName, bytes);
      backendConnected = true;
      _applyBackendOpen(opened);
    });
  }

  void _applyBackendOpen(MdbOpenResult opened) {
    backendSessionId = opened.sessionId;
    backendConnected = true;
    sourceFiles
      ..clear()
      ..add(opened.fileName);
    mdbTables
      ..clear()
      ..addAll(opened.tables.map((t) => t.name));
    tableCounts.clear();
    for (final t in opened.tables) {
      tableCounts[t.name] = t.rows;
    }
    _mdbCache.clear();
    activeTable = null;
    activeTableName = null;
    final failed = opened.tables.where((t) => t.rows < 0).length;
    status = '${opened.fileName}: ${opened.tables.length} tables loaded';
    _add('${opened.fileName}: ${opened.tables.length} tables loaded via ${opened.backend} ($failed unreadable).');
    notifyListeners();
  }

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
      _add('${pathBaseName(path)}: ${names.length} tables, $failed unreadable.');
      debugPrint('Opened ${names.length} tables from $path');
    });
  }

  Future<void> openUsersCsv(String path) async {
    await openUsersText(await readFileAsString(path), source: path);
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
      _add('USERS: ${table.rows.length} plant users loaded.');
    });
  }

  CsvTable? cachedTable(String name) => _mdbCache[name];

  void setCollected(List<CsvTable> tables) {
    collected
      ..clear()
      ..addAll(tables);
    notifyListeners();
  }

  Future<void> collectFromBackend() async {
    final sid = backendSessionId;
    if (sid == null) {
      throw StateError('Open an Access database first.');
    }
    await _run('Collect lookup values', () async {
      _setProgress(0.3, 'Extracting lookup tables from Access database...');
      final tables = await backend.collectLookupTables(sid);
      collected
        ..clear()
        ..addAll(tables);
      _add('Collected ${tables.length} lookup tables from open Access database.');
    });
  }

  Future<void> showTable(String name) async {
    if (sourceFiles.isEmpty && backendSessionId == null) return;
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
      final table = await tableData(name);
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
    final sid = backendSessionId;
    final table = sid != null
        ? await backend.fetchTable(sid, name)
        : await _reader.exportTable(sourceFiles.first, name);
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
    _add('Local database set to ${pathBaseName(path)}.');
    notifyListeners();
  }

  void setAzureTarget({
    required String server,
    required String database,
    required String user,
    String password = '',
  }) {
    azureServer = server.trim();
    azureDatabase = database.trim();
    azureUser = user.trim();
    if (password.isNotEmpty) {
      azurePassword = password;
    }
    _add('Azure target set to $azureDatabase on $azureServer as $azureUser.');
    notifyListeners();
  }

  Future<void> exportZipViaBackend(List<String> tables) async {
    final sid = backendSessionId;
    if (sid == null) {
      throw StateError('Open an Access database first.');
    }
    await _run('Export CSV (Full File)', () async {
      final result = await backend.runBackgroundJob(
        startPath: '/api/mdb/export-zip/start',
        body: {'session_id': sid, 'tables': tables},
        onProgress: _setProgress,
      );
      final exportedCount = (result['exported_count'] as num?)?.toInt() ?? 0;
      final failedCount = (result['failed_count'] as num?)?.toInt() ?? 0;
      final zipFile = (result['zip_file'] as String?) ?? 'export.zip';
      final zipSize = (result['zip_size_bytes'] as num?)?.toInt() ?? 0;
      final downloadUrl = await backend.absoluteUrl((result['download_url'] as String?) ?? '');
      final exportedTables = backend.parseTableOutputs(result);
      final failedTables = backend.parseFailedOutputs(result);

      lastOutput = JobOutputSummary(
        kind: 'csv_zip',
        title: 'CSV Export Output',
        subtitle: '$exportedCount tables exported to Tables/ & packaged into $zipFile',
        successCount: exportedCount,
        failedCount: failedCount,
        sizeLabel: _formatBytes(zipSize),
        downloadUrl: downloadUrl,
        downloadName: zipFile,
        downloadLabel: 'Download All CSVs (.zip)',
        tables: exportedTables,
        failed: failedTables,
      );
      _add('Exported $exportedCount CSV files ($failedCount skipped) into $zipFile.');
      if (kIsWeb && downloadUrl.isNotEmpty) {
        triggerBrowserDownload(downloadUrl, filename: zipFile);
      }
    });
  }

  Future<void> downloadSingleTableCsvViaBackend(String table, List<String> columns) async {
    final sid = backendSessionId;
    if (sid == null) {
      throw StateError('Open an Access database first.');
    }
    await _run('Export $table CSV', () async {
      final url = await backend.downloadCsvUrl(sid, table, columns: columns);
      final rowCount = tableCounts[table] ?? 0;
      final fileName = '${table.replaceAll(' ', '_')}.csv';
      lastOutput = JobOutputSummary(
        kind: 'csv_single',
        title: 'Single Table CSV Output',
        subtitle: '$table exported (${columns.isEmpty ? 'all' : columns.length} columns)',
        successCount: 1,
        downloadUrl: url,
        downloadName: fileName,
        downloadLabel: 'Download $fileName',
        tables: [BackendTableOutput(table: table, rows: rowCount, csvFile: fileName)],
      );
      if (kIsWeb) {
        triggerBrowserDownload(url, filename: fileName);
      }
      _add('Ready to download $fileName (${columns.isEmpty ? 'all' : columns.length} columns).');
    });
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
        await writeFileAsString('$directory/$safe.csv', table.toCsv());
      }
      _add('Wrote ${chosen.length} CSV files.');
    });
  }

  Future<void> addFilesToDatabase(List<String> tables) async {
    final sid = backendSessionId;
    if (sid != null) {
      await _run('Add file(s) to Database', () async {
        final result = await backend.runBackgroundJob(
          startPath: '/api/mdb/add-to-sqlite/start',
          body: {'session_id': sid, 'tables': tables, 'database_name': pathBaseName(databasePath)},
          onProgress: _setProgress,
        );
        final dbName = (result['database'] as String?) ?? 'Local.sqlite';
        final sizeBytes = (result['size_bytes'] as num?)?.toInt() ?? 0;
        final addedCount = (result['added_count'] as num?)?.toInt() ?? 0;
        final failedCount = (result['failed_count'] as num?)?.toInt() ?? 0;
        final downloadUrl = await backend.absoluteUrl((result['download_url'] as String?) ?? '');
        final addedTables = backend.parseTableOutputs(result);
        final failedTables = backend.parseFailedOutputs(result);

        lastOutput = JobOutputSummary(
          kind: 'sqlite',
          title: 'Local SQLite Database Output',
          subtitle: '$addedCount tables written to $dbName',
          successCount: addedCount,
          failedCount: failedCount,
          sizeLabel: _formatBytes(sizeBytes),
          downloadUrl: downloadUrl,
          downloadName: dbName,
          downloadLabel: 'Download $dbName',
          tables: addedTables,
          failed: failedTables,
        );
        _add('Wrote $addedCount tables to $dbName (${_formatBytes(sizeBytes)}, $failedCount skipped).');
      });
      return;
    }
    await _run('Add files to database', () async {
      if (sourceFiles.isEmpty) {
        throw StateError('Select one or more Access databases first.');
      }
      final tableLabel = tables.isEmpty ? 'all tables' : tables.join(', ');
      for (var i = 0; i < sourceFiles.length; i++) {
        final filePath = sourceFiles[i];
        final name = pathBaseName(filePath);
        _setProgress(i / sourceFiles.length, 'Reading $name');
        final sizeBytes = fileLengthIfExistsSync(filePath);
        if (sizeBytes == null) {
          _add('$name was not found.');
          continue;
        }
        final sizeKb = (sizeBytes / 1024).toStringAsFixed(1);
        if (name.toLowerCase().endsWith('.csv')) {
          final table = tableFromCsv(name, await readFileAsString(filePath));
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

  Future<void> exportTables(List<CsvTable> tables, String destination) async {
    await _run('Export CSV', () async {
      final fileName = pathBaseName(destination);
      if (tables.length == 1) {
        await writeFileAsString(destination, tables.single.toCsv());
        _add('Wrote ${tables.single.rows.length} rows to $fileName.');
      } else {
        final buffer = StringBuffer();
        for (final table in tables) {
          buffer.writeln('# ${table.name}');
          buffer.write(table.toCsv());
          buffer.writeln();
        }
        await writeFileAsString(destination, buffer.toString());
        final rows = tables.fold<int>(0, (sum, table) => sum + table.rows.length);
        _add('Wrote $rows rows from ${tables.length} tables to $fileName.');
      }
    });
  }

  Future<void> sendLocalToAzure(String localPath, {String password = ''}) async {
    if (backendConnected) {
      try {
        await _run('Send Local to Azure', () async {
          final result = await backend.runBackgroundJob(
            startPath: '/api/azure/upload/start',
            body: {
              'server': azureServer,
              'database': azureDatabase,
              'user': azureUser,
              'password': password.isNotEmpty ? password : azurePassword,
              'sqlite_name': pathBaseName(localPath),
              'session_id': backendSessionId,
            },
            onProgress: _setProgress,
          );
          final uploadedCount = (result['uploaded_count'] as num?)?.toInt() ?? 0;
          final failedCount = (result['failed_count'] as num?)?.toInt() ?? 0;
          final uploadedTables = backend.parseTableOutputs(result);
          final failedTables = backend.parseFailedOutputs(result);
          final dbName = (result['database'] as String?) ?? azureDatabase;
          final serverName = (result['server'] as String?) ?? azureServer;

          lastOutput = JobOutputSummary(
            kind: 'azure',
            title: 'Azure SQL Upload Output',
            subtitle: 'Target: $serverName.database.windows.net / $dbName',
            successCount: uploadedCount,
            failedCount: failedCount,
            tables: uploadedTables,
            failed: failedTables,
          );
          _add('Uploaded $uploadedCount tables to Azure $dbName ($failedCount failed).');
        });
      } catch (error) {
        lastOutput = JobOutputSummary(
          kind: 'azure',
          title: 'Azure SQL Upload Status',
          subtitle: azureDatabase.isEmpty
              ? 'Azure upload could not complete'
              : 'Target: $azureServer.database.windows.net / $azureDatabase',
          errorMessage: '$error'.replaceFirst('Bad state: ', ''),
        );
        notifyListeners();
        rethrow;
      }
      return;
    }
    await _run('Send local to Azure', () async {
      if (azureServer.isEmpty || azureDatabase.isEmpty || azureUser.isEmpty) {
        throw StateError('Enter the Azure server, database, and user before sending.');
      }
      final sizeBytes = fileLengthIfExistsSync(localPath);
      if (sizeBytes == null) {
        throw StateError('Local SQLite file was not found.');
      }
      final fileName = pathBaseName(localPath);
      final sizeKb = (sizeBytes / 1024).toStringAsFixed(1);
      _setProgress(1, 'Checked $fileName');
      _add(
        'Checked $fileName ($sizeKb KB) for $azureDatabase on $azureServer.',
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

  String _formatBytes(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(2)} MB';
  }
}
