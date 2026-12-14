import 'package:flutter/material.dart';

enum Dest {
  plant,
  images,
  overview,
  manager,
  tables,
  mappers,
  sourceValues,
  azureValues,
  newValues,
  collect,
  maps,
  addAzure,
  merger,
  pipeline,
  workspace,
  activity,
}

class NavEntry {
  const NavEntry(this.dest, this.label, this.icon);

  final Dest dest;
  final String label;
  final IconData icon;
}

class NavGroup {
  const NavGroup(this.title, this.entries);

  final String title;
  final List<NavEntry> entries;
}

const navGroups = [
  NavGroup('Plant', [
    NavEntry(Dest.plant, 'Plant pages', Icons.factory_outlined),
    NavEntry(Dest.images, 'Images', Icons.photo_library_outlined),
  ]),
  NavGroup('Start', [
    NavEntry(Dest.overview, 'Overview', Icons.dashboard_outlined),
    NavEntry(Dest.manager, 'Database manager', Icons.storage_outlined),
    NavEntry(Dest.tables, 'All tables', Icons.grid_view_outlined),
  ]),
  NavGroup('Lookup pages', [
    NavEntry(Dest.mappers, 'Lookup mappers', Icons.compare_arrows),
    NavEntry(Dest.sourceValues, 'Source values', Icons.list_alt_outlined),
    NavEntry(Dest.azureValues, 'Azure values', Icons.cloud_outlined),
    NavEntry(Dest.newValues, 'New Azure values', Icons.add_box_outlined),
  ]),
  NavGroup('Pipeline', [
    NavEntry(Dest.collect, '1. Collect values', Icons.download_outlined),
    NavEntry(Dest.maps, '2. Apply maps', Icons.account_tree_outlined),
    NavEntry(Dest.addAzure, '3. Add Azure values', Icons.cloud_upload_outlined),
    NavEntry(Dest.merger, '4. Merge databases', Icons.merge_type),
    NavEntry(Dest.pipeline, 'Pipeline map', Icons.route_outlined),
  ]),
  NavGroup('Project', [
    NavEntry(Dest.workspace, 'Project folders', Icons.folder_outlined),
    NavEntry(Dest.activity, 'Activity', Icons.receipt_long_outlined),
  ]),
];

const projectRoot = '/Users/binodyadav/Downloads/DataMigration 1';
