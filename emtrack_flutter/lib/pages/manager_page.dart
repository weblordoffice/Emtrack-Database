import 'package:file_selector/file_selector.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../csv_table.dart';
import '../lookup_store.dart';
import '../migration_controller.dart';
import '../platform_io.dart';
import '../tour_prefs.dart';
import '../web_download.dart';
import '../widgets/csv_grid.dart';
import '../widgets/guided_tour.dart';

class ManagerPage extends StatefulWidget {
  const ManagerPage({super.key, required this.store, required this.jobs});

  final LookupStore store;
  final MigrationController jobs;

  @override
  State<ManagerPage> createState() => _ManagerPageState();
}

class _ManagerPageState extends State<ManagerPage> {
  final _keyUploadCard = GlobalKey();
  final _keyExportCard = GlobalKey();
  final _keyAzureCard = GlobalKey();
  final _keyOutputArea = GlobalKey();

  LookupStore get store => widget.store;
  MigrationController get jobs => widget.jobs;

  @override
  void initState() {
    super.initState();
    if (!isGuidedTourCompleted()) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        _startTour();
      });
    }
  }

  @override
  void dispose() {
    GuidedTour.dismiss();
    super.dispose();
  }

  void _startTour() {
    GuidedTour.start(
      context,
      steps: [
        TourStep(
          targetKey: _keyUploadCard,
          icon: Icons.upload_file_outlined,
          title: '1. Upload Access File (.mdb)',
          description: 'Upload your legacy EmTrack3 .mdb database here. EmTrack automatically scans all tables and row counts.',
        ),
        TourStep(
          targetKey: _keyExportCard,
          icon: Icons.table_view_outlined,
          title: '2. Export CSVs or Stage SQLite',
          description: 'Pick specific tables (or all) in one click to download a CSV ZIP bundle, export a single table, or build Local.sqlite.',
        ),
        TourStep(
          targetKey: _keyAzureCard,
          icon: Icons.cloud_upload_outlined,
          title: '3. 1-Click Upload to Azure Cloud',
          description: 'Sync your data straight to the company\'s central EmTrack4 Azure SQL database — server credentials are handled securely in the backend.',
        ),
        TourStep(
          targetKey: _keyOutputArea,
          icon: Icons.fact_check_outlined,
          title: '4. Live Progress & Output Results',
          description: 'Track live progress here. When finished, an Output Card lets you preview rows, inspect skipped queries, or download files in 1 click.',
        ),
      ],
      onComplete: markGuidedTourCompleted,
    );
  }

  @override
  Widget build(BuildContext context) {
    final hasDb = jobs.mdbTables.length > 1 || (jobs.sourceFiles.isNotEmpty && !jobs.sourceFiles.first.endsWith('USERS.csv'));
    final step1Done = hasDb;
    final step2Done = jobs.lastOutput != null &&
        (jobs.lastOutput!.kind == 'csv_zip' ||
            jobs.lastOutput!.kind == 'csv_single' ||
            jobs.lastOutput!.kind == 'sqlite');
    final step3Done = jobs.lastOutput != null &&
        jobs.lastOutput!.kind == 'azure' &&
        jobs.lastOutput!.errorMessage == null;

    final narrow = MediaQuery.sizeOf(context).width < 600;
    return SafeArea(
      child: Align(
        alignment: Alignment.topCenter,
        child: SingleChildScrollView(
          padding: EdgeInsets.fromLTRB(narrow ? 12 : 20, narrow ? 12 : 20, narrow ? 12 : 20, 28),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 920),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _WorkflowHeader(
                  step1Done: step1Done,
                  step2Done: step2Done,
                  step3Done: step3Done,
                  backendConnected: jobs.backendConnected,
                  onReplayTour: _startTour,
                  onConfigureServer: kIsWeb ? null : () => _configureServer(context),
                ),
                const SizedBox(height: 12),
                KeyedSubtree(
                  key: _keyUploadCard,
                  child: _UploadHeroCard(
                    jobs: jobs,
                    hasDb: hasDb,
                    onPickFile: () => _pickSources(context),
                  ),
                ),
                const SizedBox(height: 16),
                LayoutBuilder(
                  builder: (context, constraints) {
                    final sideBySide = constraints.maxWidth >= 680;
                    final azureCard = KeyedSubtree(
                      key: _keyAzureCard,
                      child: _AzureMigrationCard(
                        jobs: jobs,
                        hasDb: hasDb,
                        expandSpace: sideBySide,
                        onUploadAll: () => _sendAzure(context, chooseTables: false),
                        onUploadSelected: () => _sendAzure(context, chooseTables: true),
                      ),
                    );
                    final exportCard = KeyedSubtree(
                      key: _keyExportCard,
                      child: _ReportsExportCard(
                        jobs: jobs,
                        expandSpace: sideBySide,
                        onExportBundle: () => _exportAll(context),
                        onExportSingle: () => _exportOne(context),
                        onBuildSqlite: () => _addToDatabase(context),
                      ),
                    );
                    if (sideBySide) {
                      return IntrinsicHeight(
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Expanded(child: azureCard),
                            const SizedBox(width: 16),
                            Expanded(child: exportCard),
                          ],
                        ),
                      );
                    }
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        azureCard,
                        const SizedBox(height: 14),
                        exportCard,
                      ],
                    );
                  },
                ),
                const SizedBox(height: 16),
                KeyedSubtree(
                  key: _keyOutputArea,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _StatusBox(
                        text: jobs.status,
                        busy: jobs.busy,
                        progress: jobs.progress,
                      ),
                      if (jobs.lastOutput != null) ...[
                        const SizedBox(height: 14),
                        _OutputPanel(output: jobs.lastOutput!, jobs: jobs),
                      ],
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _pickSources(BuildContext context) async {
    const group = XTypeGroup(label: 'Access databases', extensions: ['mdb', 'accdb']);
    final files = await openFiles(acceptedTypeGroups: [group]);
    if (files.isEmpty || !context.mounted) return;
    if (kIsWeb || jobs.backendConnected) {
      final first = files.first;
      final bytes = await first.readAsBytes();
      if (!context.mounted) return;
      await _guard(context, () => jobs.uploadMdbBytes(first.name, bytes));
      return;
    }
    final paths = files.map((file) => file.path).toList();
    final mdb = paths.cast<String?>().firstWhere(
      (path) {
        final lower = path!.toLowerCase();
        return lower.endsWith('.mdb') || lower.endsWith('.accdb');
      },
      orElse: () => null,
    );
    if (mdb != null) {
      await _guard(context, () => jobs.openMdb(mdb));
      if (!context.mounted) return;
    }
    jobs.setSourceFiles(paths);
  }

  Future<void> _addToDatabase(BuildContext context) async {
    if (jobs.sourceFiles.isEmpty && jobs.mdbTables.isEmpty) {
      _toast(context, 'Upload an Access (.mdb) file first.');
      return;
    }
    final selected = await _pickTablesDialog(context);
    if (selected == null || !context.mounted) return;
    await _guard(context, () => jobs.addFilesToDatabase(selected));
  }

  Future<void> _exportAll(BuildContext context) async {
    if (jobs.sourceFiles.isEmpty && jobs.mdbTables.isEmpty) {
      _toast(context, 'Upload an Access (.mdb) file first.');
      return;
    }
    final selected = await _pickTablesDialog(context);
    if (selected == null || !context.mounted) return;
    if (jobs.backendSessionId != null) {
      await _guard(context, () => jobs.exportZipViaBackend(selected));
      return;
    }
    if (jobs.mdbTables.isNotEmpty) {
      final directory = await getDirectoryPath(confirmButtonText: 'Export here');
      if (directory == null || !context.mounted) return;
      await _guard(context, () => jobs.exportMdbToDirectory(directory, selected));
      return;
    }
    final bundle = store.bundle('values');
    if (bundle == null) {
      _toast(context, 'No tables are open.');
      return;
    }
    final location = await getSaveLocation(
      suggestedName: 'lookup_values.csv',
      acceptedTypeGroups: const [XTypeGroup(label: 'CSV', extensions: ['csv'])],
    );
    if (location == null || !context.mounted) return;
    await _guard(context, () => jobs.exportTables(bundle.tables, location.path));
  }

  Future<List<String>?> _pickTablesDialog(BuildContext context) async {
    if (jobs.mdbTables.isEmpty) {
      _toast(context, 'Open an Access database first.');
      return null;
    }
    final picked = await showDialog<List<String>>(
      context: context,
      builder: (context) => _TablePicker(tables: jobs.mdbTables, counts: jobs.tableCounts),
    );
    if (picked == null) return null;
    if (picked.isEmpty) {
      if (context.mounted) _toast(context, 'Select at least one table.');
      return null;
    }
    return picked;
  }

  Future<void> _sendAzure(BuildContext context, {required bool chooseTables}) async {
    if (jobs.backendConnected || kIsWeb) {
      if (chooseTables) {
        final selected = await _pickTablesDialog(context);
        if (selected == null || !context.mounted) return;
        await _guard(context, () => jobs.addFilesToDatabase(selected));
        if (!context.mounted) return;
      }
      await _guard(context, () => jobs.sendLocalToAzure(pathBaseName(jobs.databasePath)));
      return;
    }
    const group = XTypeGroup(label: 'SQLite Databases', extensions: ['sqlite', 'db']);
    final file = await openFile(acceptedTypeGroups: [group]);
    if (file == null || !context.mounted) return;
    await _guard(context, () => jobs.sendLocalToAzure(file.path));
  }

  Future<void> _exportOne(BuildContext context) async {
    if (jobs.mdbTables.isEmpty) {
      _toast(context, 'Upload an Access (.mdb) file first.');
      return;
    }
    final choice = await showDialog<_ColumnChoice>(
      context: context,
      builder: (context) => _ColumnPicker(jobs: jobs),
    );
    if (choice == null || !context.mounted) return;
    if (jobs.backendSessionId != null) {
      await _guard(context, () => jobs.downloadSingleTableCsvViaBackend(choice.table, choice.columns));
      return;
    }
    final table = await jobs.tableData(choice.table);
    final exported = _withColumns(table, choice.columns);
    if (!context.mounted) return;
    if (kIsWeb) {
      final dataUri = Uri.dataFromString(exported.toCsv(), mimeType: 'text/csv').toString();
      triggerBrowserDownload(dataUri, filename: '${exported.name.replaceAll(' ', '_')}.csv');
      return;
    }
    final location = await getSaveLocation(
      suggestedName: '${exported.name.replaceAll(' ', '_')}.csv',
      acceptedTypeGroups: const [XTypeGroup(label: 'CSV', extensions: ['csv'])],
    );
    if (location == null || !context.mounted) return;
    await _guard(context, () => jobs.exportTables([exported], location.path));
  }

  CsvTable _withColumns(CsvTable table, List<String> columns) {
    final indexes = <int>[
      for (final name in columns)
        if (table.columns.contains(name)) table.columns.indexOf(name),
    ];
    return CsvTable(
      name: table.name,
      columns: [for (final index in indexes) table.columns[index]],
      rows: [
        for (final row in table.rows)
          [for (final index in indexes) index < row.length ? row[index] : ''],
      ],
    );
  }

  Future<void> _guard(BuildContext context, Future<Object?> Function() action) async {
    try {
      await action();
    } catch (error) {
      if (!context.mounted) return;
      _toast(context, '$error'.replaceFirst('Bad state: ', ''));
    }
  }

  void _toast(BuildContext context, String message) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _configureServer(BuildContext context) async {
    final current = await jobs.backend.baseUrl;
    if (!context.mounted) return;
    final ctrl = TextEditingController(text: current);
    final url = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFFF3F6F4),
        title: const Text('Backend Server URL'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(
            labelText: 'Server URL (e.g. http://192.168.1.10:8080)',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, ctrl.text), child: const Text('Connect')),
        ],
      ),
    );
    if (url == null || !context.mounted) return;
    final ok = await jobs.setBackendUrlAndConnect(url);
    if (!context.mounted) return;
    _toast(context, ok ? 'Connected to backend server.' : 'Could not reach server at $url');
  }
}

class _ColumnChoice {
  const _ColumnChoice(this.table, this.columns);

  final String table;
  final List<String> columns;
}

class _WorkflowHeader extends StatelessWidget {
  const _WorkflowHeader({
    required this.step1Done,
    required this.step2Done,
    required this.step3Done,
    required this.backendConnected,
    required this.onReplayTour,
    this.onConfigureServer,
  });

  final bool step1Done;
  final bool step2Done;
  final bool step3Done;
  final bool backendConnected;
  final VoidCallback onReplayTour;
  final VoidCallback? onConfigureServer;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final compact = constraints.maxWidth < 600;
        final actionRow = Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (onConfigureServer != null) ...[
              OutlinedButton.icon(
                onPressed: onConfigureServer,
                style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 34),
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  side: BorderSide(color: backendConnected ? const Color(0xFFBCE3CC) : const Color(0xFFD5E2DB)),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                ),
                icon: Icon(
                  backendConnected ? Icons.cloud_done_outlined : Icons.link_outlined,
                  size: 15,
                  color: backendConnected ? const Color(0xFF1F7A4D) : const Color(0xFF667085),
                ),
                label: const Text('Server', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF163026))),
              ),
              const SizedBox(width: 6),
            ],
            OutlinedButton.icon(
              onPressed: onReplayTour,
              style: OutlinedButton.styleFrom(
                minimumSize: const Size(0, 34),
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                side: const BorderSide(color: Color(0xFFD5E2DB)),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
              ),
              icon: const Icon(Icons.help_outline, size: 15, color: Color(0xFF1F7A4D)),
              label: const Text('Guide', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF163026))),
            ),
          ],
        );

        final chips = compact
            ? Row(
                children: [
                  Expanded(child: _WorkflowStepChip(number: '1', label: 'Upload', done: step1Done, active: !step1Done, compact: true)),
                  const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 2),
                    child: Icon(Icons.chevron_right, size: 14, color: Color(0xFF98A2B3)),
                  ),
                  Expanded(child: _WorkflowStepChip(number: '2', label: 'Export', done: step2Done, active: step1Done && !step2Done, compact: true)),
                  const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 2),
                    child: Icon(Icons.chevron_right, size: 14, color: Color(0xFF98A2B3)),
                  ),
                  Expanded(child: _WorkflowStepChip(number: '3', label: 'Azure', done: step3Done, active: step2Done && !step3Done, compact: true)),
                ],
              )
            : Wrap(
                spacing: 8,
                runSpacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  const Text(
                    'Migration Workspace',
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: Color(0xFF163026)),
                  ),
                  const SizedBox(width: 4),
                  _WorkflowStepChip(number: '1', label: 'Upload .mdb', done: step1Done, active: !step1Done),
                  const Icon(Icons.chevron_right, size: 16, color: Color(0xFF98A2B3)),
                  _WorkflowStepChip(number: '2', label: 'Export / Stage', done: step2Done, active: step1Done && !step2Done),
                  const Icon(Icons.chevron_right, size: 16, color: Color(0xFF98A2B3)),
                  _WorkflowStepChip(number: '3', label: 'Upload Azure', done: step3Done, active: step2Done && !step3Done),
                ],
              );

        return Container(
          padding: EdgeInsets.symmetric(horizontal: compact ? 12 : 16, vertical: 12),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: const Color(0xFFE3EAE6)),
            boxShadow: const [BoxShadow(color: Color(0x0A163026), blurRadius: 12, offset: Offset(0, 4))],
          ),
          child: compact
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        const Expanded(
                          child: Text(
                            'Migration Workspace',
                            style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: Color(0xFF163026)),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        const SizedBox(width: 8),
                        actionRow,
                      ],
                    ),
                    const SizedBox(height: 10),
                    chips,
                  ],
                )
              : Row(
                  children: [
                    Expanded(child: chips),
                    const SizedBox(width: 8),
                    actionRow,
                  ],
                ),
        );
      },
    );
  }
}

class _WorkflowStepChip extends StatelessWidget {
  const _WorkflowStepChip({
    required this.number,
    required this.label,
    required this.done,
    required this.active,
    this.compact = false,
  });

  final String number;
  final String label;
  final bool done;
  final bool active;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final bg = done
        ? const Color(0xFFE5F3EB)
        : active
            ? const Color(0xFFEFF6FF)
            : const Color(0xFFF8FAFC);
    final fg = done
        ? const Color(0xFF1F7A4D)
        : active
            ? const Color(0xFF1D4ED8)
            : const Color(0xFF667085);
    return Container(
      padding: EdgeInsets.symmetric(horizontal: compact ? 6 : 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fg.withValues(alpha: 0.28)),
      ),
      child: Row(
        mainAxisSize: compact ? MainAxisSize.max : MainAxisSize.min,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(done ? Icons.check_circle : Icons.radio_button_checked, size: 12, color: fg),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              '$number. $label',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: compact ? 11 : 12, fontWeight: FontWeight.w700, color: fg),
            ),
          ),
        ],
      ),
    );
  }
}

class _UploadHeroCard extends StatelessWidget {
  const _UploadHeroCard({
    required this.jobs,
    required this.hasDb,
    required this.onPickFile,
  });

  final MigrationController jobs;
  final bool hasDb;
  final VoidCallback onPickFile;

  @override
  Widget build(BuildContext context) {
    final fileName = jobs.sourceFiles.isEmpty ? 'No Access file selected' : pathBaseName(jobs.sourceFiles.first);
    final tableCount = jobs.mdbTables.length;

    return LayoutBuilder(
      builder: (context, constraints) {
        final stackVertically = constraints.maxWidth < 540;
        final iconBox = Container(
          width: 48,
          height: 48,
          decoration: BoxDecoration(
            color: hasDb ? const Color(0xFFE5F3EB) : const Color(0xFFF2F6F4),
            borderRadius: BorderRadius.circular(14),
          ),
          child: Icon(
            hasDb ? Icons.storage_rounded : Icons.upload_file_rounded,
            color: const Color(0xFF1F7A4D),
            size: 24,
          ),
        );

        final infoBlock = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              hasDb ? fileName : 'Upload Legacy Access Database (.mdb)',
              style: TextStyle(
                fontSize: stackVertically ? 15 : 16,
                fontWeight: FontWeight.w700,
                color: const Color(0xFF163026),
              ),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 4),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  hasDb
                      ? '$tableCount tables scanned & ready for export or migration'
                      : 'Select an EmTrack3 .mdb or .accdb file from your device',
                  style: const TextStyle(fontSize: 13, color: Color(0xFF475467), height: 1.35),
                ),
                if (hasDb) _MetricChip(label: '$tableCount tables', color: const Color(0xFF1F7A4D)),
              ],
            ),
          ],
        );

        final actionButton = FilledButton.icon(
          onPressed: jobs.busy ? null : onPickFile,
          style: FilledButton.styleFrom(
            minimumSize: Size(stackVertically ? double.infinity : 0, 44),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          ),
          icon: const Icon(Icons.folder_open_outlined, size: 18),
          label: Text(hasDb ? 'Change File' : 'Select .mdb File'),
        );

        return Container(
          padding: EdgeInsets.all(stackVertically ? 14 : 18),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: hasDb ? const Color(0xFFBCE3CC) : const Color(0xFFD5E2DB), width: 1.2),
            boxShadow: const [BoxShadow(color: Color(0x0D163026), blurRadius: 16, offset: Offset(0, 6))],
          ),
          child: stackVertically
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        iconBox,
                        const SizedBox(width: 12),
                        Expanded(child: infoBlock),
                      ],
                    ),
                    const SizedBox(height: 12),
                    actionButton,
                  ],
                )
              : Row(
                  children: [
                    iconBox,
                    const SizedBox(width: 14),
                    Expanded(child: infoBlock),
                    const SizedBox(width: 12),
                    actionButton,
                  ],
                ),
        );
      },
    );
  }
}

class _AzureMigrationCard extends StatelessWidget {
  const _AzureMigrationCard({
    required this.jobs,
    required this.hasDb,
    required this.expandSpace,
    required this.onUploadAll,
    required this.onUploadSelected,
  });

  final MigrationController jobs;
  final bool hasDb;
  final bool expandSpace;
  final VoidCallback onUploadAll;
  final VoidCallback onUploadSelected;

  @override
  Widget build(BuildContext context) {
    final ready = jobs.azureConfigured;
    return Container(
      padding: EdgeInsets.all(expandSpace ? 18 : 14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFBCE3CC)),
        boxShadow: const [BoxShadow(color: Color(0x0D163026), blurRadius: 16, offset: Offset(0, 6))],
      ),
      child: Column(
        mainAxisSize: expandSpace ? MainAxisSize.max : MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(
                  color: const Color(0xFFE5F3EB),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: const Icon(Icons.cloud_upload_outlined, color: Color(0xFF1F7A4D), size: 20),
              ),
              const SizedBox(width: 10),
              const Expanded(
                child: Text(
                  'Migrate to Azure Cloud',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: Color(0xFF163026)),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          const Text(
            'Automatically stages your database into Local.sqlite and syncs it to the company\'s central EmTrack4 Azure SQL server.',
            style: TextStyle(fontSize: 13, height: 1.45, color: Color(0xFF475467)),
          ),
          const SizedBox(height: 12),
          Align(
            alignment: Alignment.centerLeft,
            child: _MetricChip(
              label: ready
                  ? 'Server Ready (${jobs.azureDatabase})'
                  : 'Server Config Pending',
              color: ready ? const Color(0xFF1F7A4D) : const Color(0xFFB54708),
            ),
          ),
          if (expandSpace) const Spacer(),
          const SizedBox(height: 14),
          FilledButton.icon(
            onPressed: jobs.busy ? null : onUploadAll,
            icon: const Icon(Icons.rocket_launch_outlined, size: 18),
            label: const Text('Upload to Azure Cloud'),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: jobs.busy || !hasDb ? null : onUploadSelected,
            icon: const Icon(Icons.checklist_outlined, size: 18),
            label: const Text('Choose Specific Tables & Upload', maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
        ],
      ),
    );
  }
}

class _ReportsExportCard extends StatelessWidget {
  const _ReportsExportCard({
    required this.jobs,
    required this.expandSpace,
    required this.onExportBundle,
    required this.onExportSingle,
    required this.onBuildSqlite,
  });

  final MigrationController jobs;
  final bool expandSpace;
  final VoidCallback onExportBundle;
  final VoidCallback onExportSingle;
  final VoidCallback onBuildSqlite;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: EdgeInsets.all(expandSpace ? 18 : 14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE3EAE6)),
        boxShadow: const [BoxShadow(color: Color(0x0D163026), blurRadius: 16, offset: Offset(0, 6))],
      ),
      child: Column(
        mainAxisSize: expandSpace ? MainAxisSize.max : MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(
                  color: const Color(0xFFEFF6FF),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: const Icon(Icons.file_download_outlined, color: Color(0xFF1D4ED8), size: 20),
              ),
              const SizedBox(width: 10),
              const Expanded(
                child: Text(
                  'Export Reports & Local Files',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: Color(0xFF163026)),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          const Text(
            'Pick tables to download clean CSV spreadsheets (.zip), inspect a single table, or generate a local SQLite backup.',
            style: TextStyle(fontSize: 13, height: 1.45, color: Color(0xFF475467)),
          ),
          if (expandSpace) const Spacer(),
          const SizedBox(height: 14),
          OutlinedButton.icon(
            onPressed: jobs.busy ? null : onExportBundle,
            icon: const Icon(Icons.folder_zip_outlined, size: 18, color: Color(0xFF1F7A4D)),
            label: const Text('Export CSV Bundle (.zip)', maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: jobs.busy ? null : onExportSingle,
            icon: const Icon(Icons.table_chart_outlined, size: 18, color: Color(0xFF1D4ED8)),
            label: const Text('Export Single Table (Custom Columns)', maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: jobs.busy ? null : onBuildSqlite,
            icon: const Icon(Icons.storage_outlined, size: 18, color: Color(0xFF475467)),
            label: const Text('Build & Download Local.sqlite', maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
        ],
      ),
    );
  }
}

class _TkButton extends StatelessWidget {
  const _TkButton({required this.label, required this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      height: 44,
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          backgroundColor: Colors.white,
          disabledBackgroundColor: const Color(0xFFF7FAF8),
          foregroundColor: const Color(0xFF163026),
          disabledForegroundColor: const Color(0xFF8AA094),
          side: const BorderSide(color: Color(0xFFD5E2DB)),
          shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(12))),
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        ),
        child: Text(
          label,
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, height: 1.2),
        ),
      ),
    );
  }
}

class _StatusBox extends StatelessWidget {
  const _StatusBox({required this.text, required this.busy, required this.progress});

  final String text;
  final bool busy;
  final double progress;

  @override
  Widget build(BuildContext context) {
    final pct = (progress * 100).clamp(0, 100).round();
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: busy ? const Color(0xFF1F7A4D) : const Color(0xFFE3EAE6)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(
                busy ? Icons.sync : Icons.info_outline,
                size: 18,
                color: busy ? const Color(0xFF1F7A4D) : const Color(0xFF667085),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  text,
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: Color(0xFF163026)),
                ),
              ),
              if (busy && progress > 0)
                Text(
                  '$pct%',
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Color(0xFF1F7A4D)),
                ),
            ],
          ),
          if (busy) ...[
            const SizedBox(height: 10),
            ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: LinearProgressIndicator(
                value: progress > 0 ? progress : null,
                minHeight: 7,
                color: const Color(0xFF1F7A4D),
                backgroundColor: const Color(0xFFE5F3EB),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _OutputPanel extends StatefulWidget {
  const _OutputPanel({required this.output, required this.jobs});

  final JobOutputSummary output;
  final MigrationController jobs;

  @override
  State<_OutputPanel> createState() => _OutputPanelState();
}

class _OutputPanelState extends State<_OutputPanel> {
  String _query = '';
  bool _showFailed = false;

  @override
  Widget build(BuildContext context) {
    final out = widget.output;
    final hasError = out.errorMessage != null;
    final q = _query.trim().toLowerCase();
    final filtered = [
      for (final item in out.tables)
        if (q.isEmpty || item.table.toLowerCase().contains(q)) item,
    ];

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: hasError ? const Color(0xFFFFF5F5) : const Color(0xFFF3FAF6),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: hasError ? const Color(0xFFF5C2C7) : const Color(0xFFBCE3CC)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(
                hasError ? Icons.error_outline : Icons.check_circle_outline,
                color: hasError ? const Color(0xFFB42318) : const Color(0xFF1F7A4D),
                size: 22,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(out.title, style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700, color: Color(0xFF163026))),
                    Text(out.subtitle, style: const TextStyle(fontSize: 12.5, color: Color(0xFF475467))),
                  ],
                ),
              ),
            ],
          ),
          if (out.errorMessage != null) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFF5C2C7)),
              ),
              child: Text(out.errorMessage!, style: const TextStyle(color: Color(0xFFB42318), fontSize: 13)),
            ),
          ],
          if (!hasError) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                _MetricChip(label: '${out.successCount} processed', color: const Color(0xFF1F7A4D)),
                if (out.failedCount > 0)
                  _MetricChip(label: '${out.failedCount} skipped', color: const Color(0xFFB54708)),
                if (out.sizeLabel != null)
                  _MetricChip(label: 'Size: ${out.sizeLabel}', color: const Color(0xFF163026)),
              ],
            ),
          ],
          if (out.downloadUrl != null && out.downloadUrl!.isNotEmpty) ...[
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: () => triggerBrowserDownload(out.downloadUrl!, filename: out.downloadName),
              icon: const Icon(Icons.download),
              label: Text(out.downloadLabel ?? 'Download Output'),
            ),
          ],
          if (out.tables.isNotEmpty) ...[
            const SizedBox(height: 12),
            TextField(
              decoration: const InputDecoration(
                hintText: 'Filter output tables...',
                prefixIcon: Icon(Icons.search, size: 18),
                isDense: true,
              ),
              onChanged: (v) => setState(() => _query = v),
            ),
            const SizedBox(height: 8),
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 260),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: const Color(0xFFE3EAE6)),
                ),
                child: ListView.separated(
                  shrinkWrap: true,
                  itemCount: filtered.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (context, index) {
                    final item = filtered[index];
                    return ListTile(
                      dense: true,
                      title: Text(item.table, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                      subtitle: Text('${item.rows} rows${item.csvFile != null ? ' · ${item.csvFile}' : ''}', style: const TextStyle(fontSize: 11)),
                      trailing: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          if (widget.jobs.backendSessionId != null) ...[
                            TextButton(
                              onPressed: () {
                                widget.jobs.showTable(item.table);
                                Navigator.of(context).push(
                                  MaterialPageRoute<void>(
                                    builder: (_) => _OutputPreviewPage(jobs: widget.jobs, name: item.table),
                                  ),
                                );
                              },
                              child: const Text('Preview'),
                            ),
                            IconButton(
                              tooltip: 'Download ${item.table}.csv',
                              icon: const Icon(Icons.download_outlined, size: 18),
                              onPressed: () async {
                                final sid = widget.jobs.backendSessionId;
                                if (sid == null) return;
                                final url = await widget.jobs.backend.downloadCsvUrl(sid, item.table);
                                triggerBrowserDownload(url, filename: '${item.table}.csv');
                              },
                            ),
                          ],
                        ],
                      ),
                    );
                  },
                ),
              ),
            ),
          ],
          if (out.failed.isNotEmpty) ...[
            const SizedBox(height: 8),
            InkWell(
              onTap: () => setState(() => _showFailed = !_showFailed),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  children: [
                    Icon(_showFailed ? Icons.expand_less : Icons.expand_more, size: 18, color: const Color(0xFFB54708)),
                    const SizedBox(width: 4),
                    Text(
                      '${_showFailed ? 'Hide' : 'Show'} ${out.failed.length} skipped Access views/queries',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFFB54708)),
                    ),
                  ],
                ),
              ),
            ),
            if (_showFailed)
              ConstrainedBox(
                constraints: const BoxConstraints(maxHeight: 150),
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: const Color(0xFFF5C2C7)),
                  ),
                  child: ListView.separated(
                    shrinkWrap: true,
                    itemCount: out.failed.length,
                    separatorBuilder: (_, _) => const Divider(height: 1),
                    itemBuilder: (_, idx) {
                      final f = out.failed[idx];
                      return ListTile(
                        dense: true,
                        title: Text(f.table, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        subtitle: Text(f.error, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 11)),
                      );
                    },
                  ),
                ),
              ),
          ],
        ],
      ),
    );
  }
}

class _MetricChip extends StatelessWidget {
  const _MetricChip({required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Text(label, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color)),
    );
  }
}

class _OutputPreviewPage extends StatelessWidget {
  const _OutputPreviewPage({required this.jobs, required this.name});

  final MigrationController jobs;
  final String name;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: jobs,
      builder: (context, _) {
        final table = jobs.activeTable;
        final ready = table != null && table.name == name;
        return Scaffold(
          appBar: AppBar(
            title: Text(name),
            actions: [
              if (jobs.backendSessionId != null)
                IconButton(
                  tooltip: 'Download CSV',
                  icon: const Icon(Icons.download),
                  onPressed: () async {
                    final url = await jobs.backend.downloadCsvUrl(jobs.backendSessionId!, name);
                    triggerBrowserDownload(url, filename: '$name.csv');
                  },
                ),
            ],
          ),
          body: ready
              ? Padding(padding: const EdgeInsets.all(12), child: CsvGrid(table: table, rows: table.rows))
              : const Center(child: CircularProgressIndicator(color: Colors.black)),
        );
      },
    );
  }
}

class _TablePicker extends StatefulWidget {
  const _TablePicker({required this.tables, this.counts = const {}});

  final List<String> tables;
  final Map<String, int> counts;

  @override
  State<_TablePicker> createState() => _TablePickerState();
}

class _TablePickerState extends State<_TablePicker> {
  late final List<bool> _selected = List<bool>.filled(widget.tables.length, true);
  String _query = '';

  @override
  Widget build(BuildContext context) {
    final q = _query.trim().toLowerCase();
    final visible = [
      for (var i = 0; i < widget.tables.length; i++)
        if (q.isEmpty || widget.tables[i].toLowerCase().contains(q)) i,
    ];
    final selectedCount = _selected.where((v) => v).length;
    return Dialog(
      backgroundColor: const Color(0xFFF3F6F4),
      insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(16))),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 640, maxHeight: 680),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Select Tables ($selectedCount/${widget.tables.length})', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              TextField(
                decoration: const InputDecoration(
                  hintText: 'Search tables...',
                  prefixIcon: Icon(Icons.search, size: 18),
                  isDense: true,
                ),
                onChanged: (v) => setState(() => _query = v),
              ),
              const SizedBox(height: 8),
              Expanded(
                child: ListView(
                  children: [
                    for (final i in visible)
                      CheckboxListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        controlAffinity: ListTileControlAffinity.leading,
                        value: _selected[i],
                        title: Text(widget.tables[i]),
                        subtitle: widget.counts[widget.tables[i]] == null
                            ? null
                            : Text(
                                widget.counts[widget.tables[i]]! < 0
                                    ? 'View / query'
                                    : '${widget.counts[widget.tables[i]]} rows',
                                style: const TextStyle(fontSize: 11),
                              ),
                        onChanged: (value) => setState(() => _selected[i] = value ?? false),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(child: _TkButton(label: 'Select All', onPressed: () => setState(() => _selected.fillRange(0, _selected.length, true)))),
                  const SizedBox(width: 8),
                  Expanded(child: _TkButton(label: 'Select None', onPressed: () => setState(() => _selected.fillRange(0, _selected.length, false)))),
                ],
              ),
              const SizedBox(height: 8),
              FilledButton(
                onPressed: () => Navigator.pop(context, [
                  for (var i = 0; i < widget.tables.length; i++)
                    if (_selected[i]) widget.tables[i],
                ]),
                child: Text('Confirm Selection ($selectedCount)'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ColumnPicker extends StatefulWidget {
  const _ColumnPicker({required this.jobs});

  final MigrationController jobs;

  @override
  State<_ColumnPicker> createState() => _ColumnPickerState();
}

class _ColumnPickerState extends State<_ColumnPicker> {
  late String _table = widget.jobs.mdbTables.first;
  List<String> _columns = const [];
  List<bool> _selected = const [];
  var _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load(_table);
  }

  Future<void> _load(String name) async {
    setState(() {
      _table = name;
      _loading = true;
      _error = null;
    });
    try {
      final table = await widget.jobs.tableData(name);
      if (!mounted || _table != name) return;
      setState(() {
        _columns = List<String>.of(table.columns);
        _selected = List<bool>.filled(_columns.length, true);
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _columns = const [];
        _selected = const [];
        _loading = false;
        _error = '$error'.replaceFirst('Bad state: ', '');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      backgroundColor: const Color(0xFFF3F6F4),
      insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(16))),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 520, maxHeight: 640),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Select Table and Columns', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: const Color(0xFFD5E2DB)),
                ),
                child: DropdownButtonHideUnderline(
                  child: DropdownButton<String>(
                    value: _table,
                    isExpanded: true,
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    items: [
                      for (final name in widget.jobs.mdbTables)
                        DropdownMenuItem(value: name, child: Text(name, overflow: TextOverflow.ellipsis)),
                    ],
                    onChanged: (value) {
                      if (value == null || value == _table) return;
                      _load(value);
                    },
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Expanded(
                child: _loading
                    ? const Center(child: CircularProgressIndicator(color: Colors.black))
                    : _error != null
                        ? Center(child: Text(_error!, textAlign: TextAlign.center))
                        : ListView(
                            children: [
                              for (var i = 0; i < _columns.length; i++)
                                CheckboxListTile(
                                  dense: true,
                                  contentPadding: EdgeInsets.zero,
                                  controlAffinity: ListTileControlAffinity.leading,
                                  value: _selected[i],
                                  title: Text(_columns[i]),
                                  onChanged: (value) => setState(() => _selected[i] = value ?? false),
                                ),
                            ],
                          ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: _TkButton(
                      label: 'Select All',
                      onPressed: _selected.isEmpty ? null : () => setState(() => _selected.fillRange(0, _selected.length, true)),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: _TkButton(
                      label: 'Select None',
                      onPressed: _selected.isEmpty ? null : () => setState(() => _selected.fillRange(0, _selected.length, false)),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              FilledButton(
                onPressed: _loading || _selected.isEmpty
                    ? null
                    : () => Navigator.pop(
                          context,
                          _ColumnChoice(_table, [
                            for (var i = 0; i < _columns.length; i++)
                              if (_selected[i]) _columns[i],
                          ]),
                        ),
                child: const Text('Export Selected Columns'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
