import 'package:flutter/material.dart';

import '../lookup_store.dart';
import '../nav.dart';
import '../widgets/section.dart';

class OverviewPage extends StatelessWidget {
  const OverviewPage({super.key, required this.store, required this.onOpen});

  final LookupStore store;
  final ValueChanged<Dest> onOpen;

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: 'Overview',
      subtitle: 'The plant screens, lookup tables, and the Python migration steps.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: [
          Row(
            children: [
              Expanded(child: StatCard(label: 'Tables', value: '${store.tableCount}', detail: 'Lookup files in the app.')),
              const SizedBox(width: 10),
              Expanded(child: StatCard(label: 'Rows', value: '${store.rowCount}', detail: 'Open them from Lookups.')),
            ],
          ),
          const SizedBox(height: 14),
          _link(context, Icons.storage_outlined, 'Database Manager', 'The Python home window.', Dest.manager),
          _link(context, Icons.factory_outlined, 'Plant pages', 'The Access forms, including login.', Dest.plant),
          _link(context, Icons.compare_arrows, 'Lookup mappers', 'Old values matched to Azure.', Dest.mappers),
          _link(context, Icons.route_outlined, 'Pipeline', 'Collect, map, add, then merge.', Dest.pipeline),
        ],
      ),
    );
  }

  Widget _link(BuildContext context, IconData icon, String title, String detail, Dest dest) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Card(
        child: ListTile(
          leading: Icon(icon, color: const Color(0xFF1F7A4D)),
          title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
          subtitle: Text(detail),
          trailing: const Icon(Icons.chevron_right, color: Color(0xFF1F7A4D)),
          onTap: () => onOpen(dest),
        ),
      ),
    );
  }
}
