import 'package:flutter/material.dart';

import '../lookup_store.dart';
import '../nav.dart';
import '../widgets/section.dart';

class PipelinePage extends StatelessWidget {
  const PipelinePage({super.key, required this.store, required this.onOpen});

  final LookupStore store;
  final ValueChanged<Dest> onOpen;

  @override
  Widget build(BuildContext context) {
    const steps = [
      (1, 'Collect values', 'getDataToMap.py', 'Reads Databases/*.mdb and writes LookUpValues plus CurrentAzureValues.', Dest.collect),
      (2, 'Apply maps', 'applyBasicMap.py', 'Matches LookUpValues to CurrentAzureValues and writes LookUpMappers. Removal reason, tire size, tire type, and vehicle model use the Mapping Information workbooks.', Dest.maps),
      (3, 'Collect and map', 'getDataAndMap.py', 'Runs getDataToMap.py, then applyBasicMap.py. Same two steps, one command.', Dest.pipeline),
      (4, 'Add Azure values', 'addAzure.py', 'Runs generateNewAzureValues.py, then AddNewAzureValues.py.', Dest.addAzure),
      (5, 'Merge databases', 'EmTrackMerger.py', 'Runs collect, then maps, then opens Database Manager and calls EmTrack_database_merger().', Dest.merger),
    ];
    final pad = pagePadding(context);
    return PageFrame(
      title: 'Pipeline',
      subtitle: '${store.tableCount} lookup tables are already loaded from the Python folders.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: [
          for (final step in steps)
            Card(
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: const Color(0xFFE5F3EB),
                  foregroundColor: const Color(0xFF1F7A4D),
                  child: Text('${step.$1}'),
                ),
                title: Text(step.$2),
                subtitle: Text('${step.$3}\n${step.$4}'),
                isThreeLine: true,
                trailing: const Icon(Icons.chevron_right),
                onTap: () => onOpen(step.$5),
              ),
            ),
          const SizedBox(height: 8),
          const Text('Scripts that are not their own window', style: TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          const Card(
            child: Column(
              children: [
                ListTile(
                  title: Text('DatabaseManager.py'),
                  subtitle: Text('The only window. Home has its buttons: Select File(s), Select Database (disabled), Export .csv full, Export .csv one table, Add file(s) to Database, Send Local to Azure. Popups: Tables?, Select Tables, Select Table and Columns.'),
                ),
                ListTile(
                  title: Text('AccessToCSV.py'),
                  subtitle: Text('The engine behind those buttons. It lists tables, dumps CSV into Tables, logs into Logs, writes unmatched rows into Non-Added Values, and sends a local SQLite file toward Azure.'),
                ),
                ListTile(
                  title: Text('generateNewAzureValues.py'),
                  subtitle: Text('Reads Mapping Information workbooks and writes New Look Up Table Values/TireSize.csv and VehicleModel.csv.'),
                ),
                ListTile(
                  title: Text('AddNewAzureValues.py'),
                  subtitle: Text('Inserts those new lookup rows into Azure. It still needs the Azure connection from the Python machine.'),
                ),
                ListTile(
                  title: Text('main_otr_eco_drive.py'),
                  subtitle: Text('A separate OTR SQL script. It is not part of the migration window and it is not a page here.'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
