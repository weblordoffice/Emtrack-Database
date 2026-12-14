import 'dart:io';

import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../csv_table.dart';
import '../lookup_store.dart';
import '../migration_controller.dart';

class ManagerPage extends StatelessWidget {
  const ManagerPage({super.key, required this.store, required this.jobs});

  final LookupStore store;
  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    final fileLabel = jobs.sourceFiles.isEmpty
        ? 'Select file(s)...'
        : jobs.sourceFiles.map((path) => path.split(Platform.pathSeparator).last).join(', ');
    final databaseLabel = jobs.databasePath.split(Platform.pathSeparator).last;

    return SafeArea(
      child: Align(
          alignment: Alignment.topCenter,
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 16),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: const Color(0xFFE3EAE6)),
                  boxShadow: const [BoxShadow(color: Color(0x14163026), blurRadius: 18, offset: Offset(0, 8))],
                ),
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _PythonHome(
                        fileLabel: fileLabel,
                        databaseLabel: databaseLabel.isEmpty ? 'Local.sqlite' : databaseLabel,
                        busy: jobs.busy,
                        onFiles: () => _pickSources(context),
                        onAdd: () => _addToDatabase(context),
                        onExportAll: () => _exportAll(context),
                        onExportOne: () => _exportOne(context),
                        onAzure: () => _sendAzure(context),
                      ),
                      const SizedBox(height: 10),
                      _StatusBox(
                        text: jobs.status,
                        busy: jobs.busy,
                        progress: jobs.progress,
                      ),
                    ],
                  ),
                ),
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

  Future<bool?> _askSpecifyTables(BuildContext context) {
    return showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: const Color(0xFFF3F6F4),
        title: const Text('Tables?'),
        content: const Text('Specify Tables to be added?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Yes')),
        ],
      ),
    );
  }

  Future<void> _addToDatabase(BuildContext context) async {
    if (jobs.sourceFiles.isEmpty) {
      _toast(context, 'Select file(s) first.');
      return;
    }
    if (!jobs.databasePath.toLowerCase().endsWith('.sqlite')) {
      _toast(context, 'Invalid database.');
      return;
    }
    final specify = await _askSpecifyTables(context);
    if (specify == null || !context.mounted) return;
    final selected = await _chosenTables(context, specify);
    if (selected == null || !context.mounted) return;
    await _guard(context, () => jobs.addFilesToDatabase(selected));
  }

  Future<void> _exportAll(BuildContext context) async {
    if (jobs.sourceFiles.isEmpty && jobs.mdbTables.isEmpty) {
      _toast(context, 'Select file(s) first.');
      return;
    }
    final specify = await _askSpecifyTables(context);
    if (specify == null || !context.mounted) return;
    final selected = await _chosenTables(context, specify);
    if (selected == null || !context.mounted) return;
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

  Future<List<String>?> _chosenTables(BuildContext context, bool specify) async {
    if (!specify) return const [];
    if (jobs.mdbTables.isEmpty) {
      _toast(context, 'Open an Access database first.');
      return null;
    }
    return showDialog<List<String>>(
      context: context,
      builder: (context) => _TablePicker(tables: jobs.mdbTables),
    );
  }

  Future<void> _sendAzure(BuildContext context) async {
    const group = XTypeGroup(label: 'SQLite Databases', extensions: ['sqlite', 'db']);
    final file = await openFile(acceptedTypeGroups: [group]);
    if (file == null || !context.mounted) return;
    await _guard(context, () => jobs.sendLocalToAzure(file.path));
  }

  Future<void> _exportOne(BuildContext context) async {
    if (jobs.mdbTables.isEmpty) {
      _toast(context, 'Select file(s) first.');
      return;
    }
    final choice = await showDialog<_ColumnChoice>(
      context: context,
      builder: (context) => _ColumnPicker(jobs: jobs),
    );
    if (choice == null || !context.mounted) return;
    final table = await jobs.tableData(choice.table);
    final exported = _withColumns(table, choice.columns);
    if (!context.mounted) return;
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
}

class _ColumnChoice {
  const _ColumnChoice(this.table, this.columns);

  final String table;
  final List<String> columns;
}

class _PythonHome extends StatelessWidget {
  const _PythonHome({
    required this.fileLabel,
    required this.databaseLabel,
    required this.busy,
    required this.onFiles,
    required this.onAdd,
    required this.onExportAll,
    required this.onExportOne,
    required this.onAzure,
  });

  final String fileLabel;
  final String databaseLabel;
  final bool busy;
  final VoidCallback onFiles;
  final VoidCallback onAdd;
  final VoidCallback onExportAll;
  final VoidCallback onExportOne;
  final VoidCallback onAzure;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        _PathBox(text: fileLabel),
        const SizedBox(height: 6),
        Center(
          child: FractionallySizedBox(
            widthFactor: 0.56,
            child: _TkButton(label: 'Select File(s)...', onPressed: busy ? null : onFiles),
          ),
        ),
        const SizedBox(height: 8),
        _PathBox(text: databaseLabel),
        const SizedBox(height: 6),
        const Center(
          child: FractionallySizedBox(
            widthFactor: 0.56,
            child: _TkButton(label: 'Select Database...', onPressed: null),
          ),
        ),
        const SizedBox(height: 8),
        SizedBox(
          height: 132,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: Column(
                  children: [
                    Expanded(
                      child: _TkButton(
                        label: 'Export .csv (Full File)',
                        onPressed: busy ? null : onExportAll,
                        expand: true,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Expanded(
                      child: _TkButton(
                        label: 'Export .csv (Single Table)',
                        onPressed: busy ? null : onExportOne,
                        expand: true,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: _TkButton(
                  label: 'Add file(s) to Database',
                  onPressed: busy ? null : onAdd,
                  expand: true,
                  primary: true,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 6),
        _TkButton(label: 'Send Local to Azure', onPressed: busy ? null : onAzure, primary: true),
      ],
    );
  }
}

class _TkButton extends StatelessWidget {
  const _TkButton({required this.label, required this.onPressed, this.expand = false, this.primary = false});

  final String label;
  final VoidCallback? onPressed;
  final bool expand;
  final bool primary;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      height: expand ? double.infinity : 44,
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          backgroundColor: primary ? const Color(0xFF1F7A4D) : Colors.white,
          disabledBackgroundColor: primary ? const Color(0xFFB7C9BE) : const Color(0xFFF7FAF8),
          foregroundColor: primary ? Colors.white : const Color(0xFF163026),
          disabledForegroundColor: primary ? Colors.white : const Color(0xFF8AA094),
          side: BorderSide(color: primary ? const Color(0xFF1F7A4D) : const Color(0xFFD5E2DB)),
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

class _PathBox extends StatelessWidget {
  const _PathBox({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      height: 36,
      alignment: Alignment.centerLeft,
      padding: const EdgeInsets.symmetric(horizontal: 8),
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF8),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFD5E2DB)),
      ),
      child: Text(
        text,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(color: Colors.black, fontSize: 14),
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
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(12, 14, 12, 14),
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF8),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFD5E2DB)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(text, style: const TextStyle(fontSize: 15, height: 1.3, color: Colors.black)),
          if (busy) ...[
            const SizedBox(height: 10),
            LinearProgressIndicator(
              value: progress > 0 ? progress : null,
              minHeight: 6,
              color: Colors.black,
              backgroundColor: const Color(0xFFBFBFBF),
            ),
          ],
        ],
      ),
    );
  }
}

class _TablePicker extends StatefulWidget {
  const _TablePicker({required this.tables});

  final List<String> tables;

  @override
  State<_TablePicker> createState() => _TablePickerState();
}

class _TablePickerState extends State<_TablePicker> {
  late final List<bool> _selected = List<bool>.filled(widget.tables.length, true);

  @override
  Widget build(BuildContext context) {
    return Dialog(
      backgroundColor: const Color(0xFFF3F6F4),
      insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(16))),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 640, maxHeight: 640),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Select Tables', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              Expanded(
                child: ListView(
                  children: [
                    for (var i = 0; i < widget.tables.length; i++)
                      CheckboxListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        controlAffinity: ListTileControlAffinity.leading,
                        value: _selected[i],
                        title: Text(widget.tables[i]),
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
              _TkButton(
                label: 'Confirm Selection',
                onPressed: () => Navigator.pop(context, [
                  for (var i = 0; i < widget.tables.length; i++)
                    if (_selected[i]) widget.tables[i],
                ]),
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
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Select Table and Columns', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: Colors.white,
                  border: Border.all(color: const Color(0xFF7A7A7A)),
                ),
                child: DropdownButtonHideUnderline(
                  child: DropdownButton<String>(
                    value: _table,
                    isExpanded: true,
                    padding: const EdgeInsets.symmetric(horizontal: 8),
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
              _TkButton(
                label: 'Confirm Selection',
                onPressed: _loading || _selected.isEmpty
                    ? null
                    : () => Navigator.pop(
                          context,
                          _ColumnChoice(_table, [
                            for (var i = 0; i < _columns.length; i++)
                              if (_selected[i]) _columns[i],
                          ]),
                        ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
