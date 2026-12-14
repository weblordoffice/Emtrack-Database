import 'package:flutter/material.dart';

import '../app_session.dart';
import '../migration_controller.dart';
import '../plant_forms.dart';
import '../widgets/csv_grid.dart';
import '../widgets/section.dart';

class PlantPage extends StatefulWidget {
  const PlantPage({super.key, required this.jobs, required this.session});

  final MigrationController jobs;
  final AppSession session;

  @override
  State<PlantPage> createState() => _PlantPageState();
}

class _PlantPageState extends State<PlantPage> {
  String _query = '';

  @override
  Widget build(BuildContext context) {
    final query = _query.trim().toLowerCase();
    final forms = [
      for (final form in plantForms)
        if (query.isEmpty || form.title.toLowerCase().contains(query) || form.code.toLowerCase().contains(query)) form,
    ];
    return PageFrame(
      title: 'Plant pages',
      subtitle: '${plantForms.length} plant screens. Signed in as ${widget.session.current?.name ?? ''}.',
      child: Padding(
        padding: EdgeInsets.fromLTRB(pagePadding(context), 0, pagePadding(context), 12),
        child: Column(
          children: [
            TextField(
              decoration: const InputDecoration(hintText: 'Find a plant page', prefixIcon: Icon(Icons.search), isDense: true),
              onChanged: (value) => setState(() => _query = value),
            ),
            const SizedBox(height: 8),
            Expanded(
              child: ListView(
                children: [
                  for (final group in plantGroups) ...[
                    if (forms.any((form) => form.group == group)) ...[
                      Padding(
                        padding: const EdgeInsets.fromLTRB(4, 12, 4, 6),
                        child: Text(group, style: const TextStyle(fontWeight: FontWeight.w700)),
                      ),
                      Card(
                        child: Column(
                          children: [
                            for (final form in forms.where((item) => item.group == group))
                              ListTile(
                                leading: Container(
                                  width: 36,
                                  height: 36,
                                  alignment: Alignment.center,
                                  decoration: BoxDecoration(color: const Color(0xFFE5F3EB), borderRadius: BorderRadius.circular(8)),
                                  child: const Icon(Icons.description_outlined, color: Color(0xFF1F7A4D), size: 18),
                                ),
                                title: Text(form.title),
                                subtitle: Text(form.code),
                                onTap: () {
                                  Navigator.of(context).push(
                                    MaterialPageRoute<void>(builder: (_) => _PlantFormPage(form: form, jobs: widget.jobs)),
                                  );
                                },
                              ),
                          ],
                        ),
                      ),
                    ],
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _PlantFormPage extends StatelessWidget {
  const _PlantFormPage({required this.form, required this.jobs});

  final PlantForm form;
  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(form.title)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(form.code, style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Text(form.detail),
          const SizedBox(height: 16),
          if (form.tables.isEmpty)
            const Text('This screen has no table of its own.')
          else
            for (final name in form.tables)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Card(
                  child: ListTile(
                    title: Text(name, style: const TextStyle(fontWeight: FontWeight.w700)),
                    subtitle: Text(jobs.mdbTables.contains(name) ? 'In the open database' : 'Not loaded on this phone'),
                    trailing: jobs.mdbTables.contains(name) ? const Icon(Icons.chevron_right, color: Color(0xFF1F7A4D)) : null,
                    onTap: jobs.mdbTables.contains(name)
                        ? () {
                            jobs.showTable(name);
                            Navigator.of(context).push(
                              MaterialPageRoute<void>(builder: (_) => _TableView(jobs: jobs, name: name)),
                            );
                          }
                        : null,
                  ),
                ),
              ),
        ],
      ),
    );
  }
}

class _TableView extends StatelessWidget {
  const _TableView({required this.jobs, required this.name});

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
              ? Padding(padding: const EdgeInsets.all(12), child: Card(child: Padding(padding: const EdgeInsets.all(8), child: CsvGrid(table: table, rows: table.rows))))
              : const Center(child: CircularProgressIndicator(color: Color(0xFF1F7A4D))),
        );
      },
    );
  }
}
