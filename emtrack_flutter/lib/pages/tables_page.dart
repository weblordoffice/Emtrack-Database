import 'package:flutter/material.dart';

import '../migration_controller.dart';
import '../widgets/csv_grid.dart';
import '../widgets/section.dart';

class TablesPage extends StatefulWidget {
  const TablesPage({super.key, required this.jobs});

  final MigrationController jobs;

  @override
  State<TablesPage> createState() => _TablesPageState();
}

class _TablesPageState extends State<TablesPage> {
  String _query = '';

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    final q = _query.trim().toLowerCase();
    final tables = [
      for (final name in widget.jobs.mdbTables)
        if (q.isEmpty || name.toLowerCase().contains(q)) name,
    ];
    return PageFrame(
      title: 'All tables',
      subtitle: widget.jobs.mdbTables.isEmpty
          ? 'Open an Access file from Home to list its tables.'
          : '${widget.jobs.mdbTables.length} tables in the open database.',
      child: widget.jobs.mdbTables.isEmpty
          ? const Center(child: Text('No database is open.'))
          : Padding(
              padding: EdgeInsets.fromLTRB(pad, 0, pad, 12),
              child: Column(
                children: [
                  TextField(
                    decoration: const InputDecoration(
                      hintText: 'Search tables...',
                      prefixIcon: Icon(Icons.search, size: 18),
                      isDense: true,
                    ),
                    onChanged: (value) => setState(() => _query = value),
                  ),
                  const SizedBox(height: 8),
                  Expanded(
                    child: ListView.builder(
                      itemCount: tables.length,
                      itemBuilder: (context, index) {
                        final name = tables[index];
                        final count = widget.jobs.tableCounts[name];
                        return Card(
                          child: ListTile(
                            leading: Container(
                              width: 36,
                              height: 36,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                color: const Color(0xFFE5F3EB),
                                borderRadius: BorderRadius.circular(8),
                              ),
                              child: const Icon(Icons.table_chart_outlined, color: Color(0xFF1F7A4D), size: 18),
                            ),
                            title: Text(name),
                            subtitle: Text(
                              count == null
                                  ? 'Not counted'
                                  : count < 0
                                      ? 'View / query'
                                      : '$count rows',
                            ),
                            onTap: () {
                              widget.jobs.showTable(name);
                              Navigator.of(context).push(
                                MaterialPageRoute<void>(builder: (_) => _OpenTable(jobs: widget.jobs, name: name)),
                              );
                            },
                          ),
                        );
                      },
                    ),
                  ),
                ],
              ),
            ),
    );
  }
}

class _OpenTable extends StatelessWidget {
  const _OpenTable({required this.jobs, required this.name});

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
          appBar: AppBar(title: Text(name)),
          body: ready
              ? Padding(padding: const EdgeInsets.all(12), child: CsvGrid(table: table, rows: table.rows))
              : const Center(child: CircularProgressIndicator(color: Colors.black)),
        );
      },
    );
  }
}
