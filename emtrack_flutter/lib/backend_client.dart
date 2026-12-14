import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'csv_table.dart';

class MdbTableSummary {
  const MdbTableSummary({required this.name, required this.rows});

  final String name;
  final int rows;
}

class MdbOpenResult {
  const MdbOpenResult({
    required this.sessionId,
    required this.fileName,
    required this.backend,
    required this.tables,
  });

  final String sessionId;
  final String fileName;
  final String backend;
  final List<MdbTableSummary> tables;
}

class BackendTableOutput {
  const BackendTableOutput({required this.table, required this.rows, this.csvFile});

  final String table;
  final int rows;
  final String? csvFile;
}

class BackendFailedOutput {
  const BackendFailedOutput({required this.table, required this.error});

  final String table;
  final String error;
}

class BackendJobStatus {
  const BackendJobStatus({
    required this.jobId,
    required this.kind,
    required this.status,
    required this.current,
    required this.total,
    required this.message,
    this.result,
    this.error,
  });

  final String jobId;
  final String kind;
  final String status;
  final int current;
  final int total;
  final String message;
  final Map<String, dynamic>? result;
  final String? error;
}

class BackendClient {
  BackendClient({http.Client? client}) : _client = client ?? http.Client();

  final http.Client _client;
  String? _resolvedBaseUrl;

  static const _envBaseUrl = String.fromEnvironment('API_BASE_URL');

  Future<String> get baseUrl async {
    if (_resolvedBaseUrl != null) return _resolvedBaseUrl!;
    if (_envBaseUrl.isNotEmpty) {
      _resolvedBaseUrl = _envBaseUrl;
      return _resolvedBaseUrl!;
    }
    if (kIsWeb) {
      final origin = Uri.base.origin;
      if (origin.startsWith('http') && await _ping(origin)) {
        _resolvedBaseUrl = origin;
        return origin;
      }
    }
    _resolvedBaseUrl = 'http://127.0.0.1:8080';
    return _resolvedBaseUrl!;
  }

  void setBaseUrl(String url) {
    final trimmed = url.trim().replaceAll(RegExp(r'/+$'), '');
    _resolvedBaseUrl = trimmed.isEmpty ? 'http://127.0.0.1:8080' : trimmed;
  }

  Future<bool> _ping(String base) async {
    try {
      final res = await _client.get(Uri.parse('$base/api/health')).timeout(const Duration(seconds: 2));
      return res.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  Future<bool> isAvailable() async {
    final base = await baseUrl;
    return _ping(base);
  }

  Future<({bool configured, String server, String database})> fetchAzureStatus() async {
    try {
      final base = await baseUrl;
      final res = await _client.get(Uri.parse('$base/api/azure/status')).timeout(const Duration(seconds: 5));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        return (
          configured: data['configured'] == true,
          server: (data['server'] as String?) ?? '',
          database: (data['database'] as String?) ?? '',
        );
      }
    } catch (_) {}
    return (configured: false, server: '', database: '');
  }

  Future<MdbOpenResult?> openDefaultMdb() async {
    final base = await baseUrl;
    final res = await _client.get(Uri.parse('$base/api/mdb/default')).timeout(const Duration(seconds: 15));
    if (res.statusCode != 200) return null;
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    if (data['available'] != true) return null;
    return _parseOpenResult(data);
  }

  Future<MdbOpenResult> uploadMdbBytes(String fileName, Uint8List bytes) async {
    final base = await baseUrl;
    final request = http.MultipartRequest('POST', Uri.parse('$base/api/mdb/upload'));
    request.files.add(http.MultipartFile.fromBytes('file', bytes, filename: fileName));
    final streamed = await _client.send(request).timeout(const Duration(seconds: 60));
    final body = await streamed.stream.bytesToString();
    if (streamed.statusCode != 200) {
      throw StateError(_extractError(body, 'Upload failed (${streamed.statusCode})'));
    }
    return _parseOpenResult(jsonDecode(body) as Map<String, dynamic>);
  }

  Future<CsvTable> fetchTable(String sessionId, String table, {int limit = 1000}) async {
    final base = await baseUrl;
    final uri = Uri.parse('$base/api/mdb/table').replace(
      queryParameters: {'session_id': sessionId, 'table': table, 'limit': '$limit'},
    );
    final res = await _client.get(uri).timeout(const Duration(seconds: 30));
    if (res.statusCode != 200) {
      throw StateError(_extractError(res.body, 'Failed to read table $table'));
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    return CsvTable(
      name: data['name'] as String,
      columns: [for (final col in (data['columns'] as List)) '$col'],
      rows: [
        for (final row in (data['rows'] as List))
          [for (final cell in (row as List)) '$cell'],
      ],
    );
  }

  Future<Map<String, dynamic>> runBackgroundJob({
    required String startPath,
    required Map<String, dynamic> body,
    required void Function(double progress, String message) onProgress,
  }) async {
    final base = await baseUrl;
    final startRes = await _client
        .post(
          Uri.parse('$base$startPath'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 15));
    if (startRes.statusCode != 200) {
      throw StateError(_extractError(startRes.body, 'Failed to start job (${startRes.statusCode})'));
    }
    final jobId = (jsonDecode(startRes.body) as Map<String, dynamic>)['job_id'] as String;

    while (true) {
      await Future<void>.delayed(const Duration(milliseconds: 350));
      final pollRes = await _client.get(Uri.parse('$base/api/jobs/$jobId')).timeout(const Duration(seconds: 10));
      if (pollRes.statusCode != 200) {
        throw StateError(_extractError(pollRes.body, 'Lost job status'));
      }
      final data = jsonDecode(pollRes.body) as Map<String, dynamic>;
      final status = data['status'] as String;
      final current = (data['current'] as num?)?.toInt() ?? 0;
      final total = (data['total'] as num?)?.toInt() ?? 1;
      final message = (data['message'] as String?) ?? 'Working...';
      onProgress(total > 0 ? current / total : 0, message);

      if (status == 'completed') {
        return (data['result'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      }
      if (status == 'failed') {
        throw StateError((data['error'] as String?) ?? message);
      }
    }
  }

  Future<List<CsvTable>> collectLookupTables(String sessionId) async {
    final base = await baseUrl;
    final res = await _client
        .post(
          Uri.parse('$base/api/pipeline/collect'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'session_id': sessionId}),
        )
        .timeout(const Duration(seconds: 60));
    if (res.statusCode != 200) {
      throw StateError(_extractError(res.body, 'Collect failed'));
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    return [
      for (final item in (data['tables'] as List))
        CsvTable(
          name: item['name'] as String,
          columns: [for (final col in (item['columns'] as List)) '$col'],
          rows: [
            for (final row in (item['rows'] as List))
              [for (final cell in (row as List)) '$cell'],
          ],
        ),
    ];
  }

  Future<String> downloadCsvUrl(String sessionId, String table, {List<String> columns = const []}) async {
    final base = await baseUrl;
    return Uri.parse('$base/api/mdb/download-csv').replace(
      queryParameters: {
        'session_id': sessionId,
        'table': table,
        if (columns.isNotEmpty) 'columns': columns.join(','),
      },
    ).toString();
  }

  Future<String> absoluteUrl(String relativePath) async {
    if (relativePath.startsWith('http://') || relativePath.startsWith('https://')) {
      return relativePath;
    }
    final base = await baseUrl;
    return '$base$relativePath';
  }

  List<BackendTableOutput> parseTableOutputs(Map<String, dynamic> result) {
    final list = result['tables'] as List? ?? const [];
    return [
      for (final item in list)
        BackendTableOutput(
          table: '${(item as Map)['table']}',
          rows: (item['rows'] as num?)?.toInt() ?? 0,
          csvFile: item['csv_file'] as String?,
        ),
    ];
  }

  List<BackendFailedOutput> parseFailedOutputs(Map<String, dynamic> result) {
    final list = result['failed'] as List? ?? const [];
    return [
      for (final item in list)
        BackendFailedOutput(
          table: '${(item as Map)['table']}',
          error: '${item['error']}',
        ),
    ];
  }

  MdbOpenResult _parseOpenResult(Map<String, dynamic> data) {
    return MdbOpenResult(
      sessionId: data['session_id'] as String,
      fileName: data['file_name'] as String,
      backend: (data['backend'] as String?) ?? 'pyodbc',
      tables: [
        for (final t in (data['tables'] as List))
          MdbTableSummary(name: t['name'] as String, rows: (t['rows'] as num).toInt()),
      ],
    );
  }

  String _extractError(String body, String fallback) {
    try {
      final parsed = jsonDecode(body);
      if (parsed is Map && parsed['detail'] != null) {
        return '${parsed['detail']}';
      }
    } catch (_) {}
    return fallback;
  }
}
