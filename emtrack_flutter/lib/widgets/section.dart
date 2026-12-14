import 'package:flutter/material.dart';

double pagePadding(BuildContext context) => MediaQuery.sizeOf(context).width < 960 ? 16 : 28;

class PageFrame extends StatelessWidget {
  const PageFrame({
    super.key,
    required this.title,
    required this.subtitle,
    required this.child,
  });

  final String title;
  final String subtitle;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final compact = MediaQuery.sizeOf(context).width < 960;
    final pad = pagePadding(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: EdgeInsets.fromLTRB(pad, compact ? 12 : 24, pad, 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (!compact)
                Text(
                  title,
                  style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                    height: 1.1,
                    letterSpacing: -0.4,
                    color: const Color(0xFF163026),
                  ),
                ),
              if (!compact) const SizedBox(height: 6),
              Text(subtitle, style: const TextStyle(color: Color(0xFF5E6F66), height: 1.35)),
            ],
          ),
        ),
        Expanded(child: child),
      ],
    );
  }
}

class StatCard extends StatelessWidget {
  const StatCard({super.key, required this.label, required this.value, required this.detail});

  final String label;
  final String value;
  final String detail;

  @override
  Widget build(BuildContext context) {
    return Card(
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(color: Color(0xFF1F7A4D), fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              Text(value, style: const TextStyle(fontSize: 32, fontWeight: FontWeight.w700, color: Color(0xFF163026))),
              const SizedBox(height: 6),
              Text(detail, style: const TextStyle(color: Color(0xFF5E6F66), height: 1.3)),
            ],
          ),
        ),
    );
  }
}
