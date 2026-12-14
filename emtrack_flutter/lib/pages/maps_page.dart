import 'package:flutter/material.dart';

import '../lookup_store.dart';
import '../widgets/section.dart';

class MapsPage extends StatelessWidget {
  const MapsPage({super.key, required this.store});

  final LookupStore store;

  @override
  Widget build(BuildContext context) {
    final bundle = store.bundle('mappers');
    final pad = pagePadding(context);
    return PageFrame(
      title: '2. Apply maps',
      subtitle: 'applyBasicMap.py matches source values to the mapper sheets.',
      child: bundle == null
          ? const Center(child: Text('Mappers are still loading.'))
          : ListView(
              padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
              children: [
                for (final table in bundle.tables)
                  Card(
                    child: ListTile(
                      title: Text(table.name),
                      subtitle: Text('${table.rows.length} map rows · ${table.columns.length} columns'),
                    ),
                  ),
              ],
            ),
    );
  }
}
