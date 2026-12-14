import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../csv_table.dart';

class CsvGrid extends StatelessWidget {
  const CsvGrid({super.key, required this.table, required this.rows});

  final CsvTable table;
  final List<List<String>> rows;

  @override
  Widget build(BuildContext context) {
    if (table.columns.isEmpty) {
      return const Center(child: Text('This table has no columns.'));
    }
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = math.max(128.0, constraints.maxWidth / table.columns.length);
        final tableWidth = width * table.columns.length;
        final height = constraints.maxHeight.isFinite ? constraints.maxHeight : 360.0;
        return Scrollbar(
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: SizedBox(
              width: tableWidth,
              height: height,
              child: Column(
                children: [
                  _line(table.columns, header: true, width: width),
                  const Divider(height: 1),
                  Expanded(
                    child: rows.isEmpty
                        ? const Center(child: Text('No matching rows.'))
                        : ListView.builder(
                            itemCount: rows.length,
                            itemBuilder: (context, index) => _line(rows[index], width: width, shade: index.isOdd),
                          ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _line(List<String> cells, {required double width, bool header = false, bool shade = false}) {
    return ColoredBox(
      color: header ? const Color(0xFFE5F3EB) : (shade ? const Color(0xFFF7FAF8) : Colors.white),
      child: SizedBox(
      height: header ? 42 : 36,
      child: Row(
        children: [
          for (final cell in cells)
            SizedBox(
              width: width,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 8),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Tooltip(
                    message: cell,
                    waitDuration: const Duration(milliseconds: 400),
                    child: Text(
                      cell,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontWeight: header ? FontWeight.w700 : FontWeight.w500,
                        color: header ? const Color(0xFF1F7A4D) : const Color(0xFF163026),
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
      ),
    );
  }
}
