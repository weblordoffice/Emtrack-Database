import 'package:flutter/material.dart';

import '../lookup_store.dart';
import '../widgets/section.dart';

class AzureAddPage extends StatelessWidget {
  const AzureAddPage({super.key, required this.store});

  final LookupStore store;

  @override
  Widget build(BuildContext context) {
    final bundle = store.bundle('new');
    final pad = pagePadding(context);
    return PageFrame(
      title: '3. Add Azure values',
      subtitle: 'generateNewAzureValues.py and AddNewAzureValues.py. These rows are ready to insert.',
      child: bundle == null
          ? const Center(child: Text('New Azure values are still loading.'))
          : ListView(
              padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
              children: [
                for (final table in bundle.tables)
                  Card(
                    child: ListTile(
                      title: Text(table.name),
                      subtitle: Text('${table.rows.length} new rows'),
                    ),
                  ),
              ],
            ),
    );
  }
}
