import 'package:flutter/material.dart';

enum Dest {
  manager,
  tables,
  collect,
  mappers,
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
  NavGroup('Migration', [
    NavEntry(Dest.manager, 'Database manager', Icons.storage_outlined),
    NavEntry(Dest.tables, 'All tables', Icons.grid_view_outlined),
    NavEntry(Dest.collect, 'Collect lookups', Icons.download_outlined),
  ]),
  NavGroup('Review & Logs', [
    NavEntry(Dest.mappers, 'Lookup mappers', Icons.compare_arrows),
    NavEntry(Dest.activity, 'Activity', Icons.receipt_long_outlined),
  ]),
];
