import 'dart:math' as math;

import 'package:flutter/material.dart';

class TourStep {
  const TourStep({
    required this.targetKey,
    required this.title,
    required this.description,
    this.icon = Icons.lightbulb_outline,
  });

  final GlobalKey targetKey;
  final String title;
  final String description;
  final IconData icon;
}

class GuidedTour {
  static OverlayEntry? _activeEntry;

  static bool get isShowing => _activeEntry != null;

  static void dismiss() {
    _activeEntry?.remove();
    _activeEntry = null;
  }

  static void start(
    BuildContext context, {
    required List<TourStep> steps,
    VoidCallback? onComplete,
  }) {
    if (steps.isEmpty) return;
    dismiss();
    final overlay = Overlay.of(context, rootOverlay: true);
    late OverlayEntry entry;
    entry = OverlayEntry(
      builder: (_) => _TourOverlay(
        steps: steps,
        onFinish: () {
          if (_activeEntry == entry) {
            _activeEntry = null;
          }
          entry.remove();
          onComplete?.call();
        },
      ),
    );
    _activeEntry = entry;
    overlay.insert(entry);
  }
}

class _TourOverlay extends StatefulWidget {
  const _TourOverlay({required this.steps, required this.onFinish});

  final List<TourStep> steps;
  final VoidCallback onFinish;

  @override
  State<_TourOverlay> createState() => _TourOverlayState();
}

class _TourOverlayState extends State<_TourOverlay> {
  int _index = 0;
  Rect? _targetRect;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _focusCurrent());
  }

  Future<void> _focusCurrent() async {
    if (!mounted) return;
    final step = widget.steps[_index];
    final ctx = step.targetKey.currentContext;
    if (ctx != null) {
      await Scrollable.ensureVisible(
        ctx,
        duration: const Duration(milliseconds: 240),
        curve: Curves.easeOutCubic,
        alignment: 0.35,
      );
    }
    if (!mounted) return;
    WidgetsBinding.instance.addPostFrameCallback((_) => _measureTarget());
  }

  void _measureTarget() {
    if (!mounted) return;
    final ctx = widget.steps[_index].targetKey.currentContext;
    final renderBox = ctx?.findRenderObject() as RenderBox?;
    if (renderBox == null || !renderBox.hasSize) {
      setState(() => _targetRect = null);
      return;
    }
    final topLeft = renderBox.localToGlobal(Offset.zero);
    final raw = topLeft & renderBox.size;
    setState(() => _targetRect = raw.inflate(6));
  }

  void _next() {
    if (_index + 1 >= widget.steps.length) {
      widget.onFinish();
      return;
    }
    setState(() => _index++);
    _focusCurrent();
  }

  void _prev() {
    if (_index == 0) return;
    setState(() => _index--);
    _focusCurrent();
  }

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.sizeOf(context);
    final step = widget.steps[_index];
    final rect = _targetRect;

    const cardMaxWidth = 370.0;
    const cardMargin = 16.0;
    final cardWidth = math.min(cardMaxWidth, media.width - cardMargin * 2);

    double cardLeft = cardMargin;
    double cardTop = media.height * 0.25;

    if (rect != null) {
      cardLeft = (rect.center.dx - cardWidth / 2).clamp(cardMargin, media.width - cardWidth - cardMargin);
      final spaceBelow = media.height - rect.bottom;
      final spaceAbove = rect.top;
      if (spaceBelow >= 230 || spaceBelow >= spaceAbove) {
        cardTop = (rect.bottom + 12).clamp(cardMargin, math.max(cardMargin, media.height - 260));
      } else {
        cardTop = (rect.top - 235).clamp(cardMargin, math.max(cardMargin, media.height - 260));
      }
    }

    return Material(
      type: MaterialType.transparency,
      child: Stack(
        children: [
          Positioned.fill(
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: () {},
              child: CustomPaint(
                painter: _SpotlightPainter(targetRect: rect),
              ),
            ),
          ),
          AnimatedPositioned(
            duration: const Duration(milliseconds: 220),
            curve: Curves.easeOutCubic,
            left: cardLeft,
            top: cardTop,
            width: cardWidth,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: const Color(0xFFD5E2DB)),
                boxShadow: const [
                  BoxShadow(color: Color(0x3D0F172A), blurRadius: 28, offset: Offset(0, 12)),
                ],
              ),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: const Color(0xFFE5F3EB),
                            borderRadius: BorderRadius.circular(20),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(step.icon, size: 14, color: const Color(0xFF1F7A4D)),
                              const SizedBox(width: 5),
                              Text(
                                'Step ${_index + 1} of ${widget.steps.length}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                  color: Color(0xFF1F7A4D),
                                ),
                              ),
                            ],
                          ),
                        ),
                        const Spacer(),
                        TextButton(
                          onPressed: widget.onFinish,
                          style: TextButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                            minimumSize: Size.zero,
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          ),
                          child: const Text('Skip tour', style: TextStyle(fontSize: 12, color: Color(0xFF667085))),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Text(
                      step.title,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: Color(0xFF163026)),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      step.description,
                      style: const TextStyle(fontSize: 13.5, height: 1.45, color: Color(0xFF475467)),
                    ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            for (var i = 0; i < widget.steps.length; i++)
                              Container(
                                width: i == _index ? 16 : 6,
                                height: 6,
                                margin: const EdgeInsets.only(right: 4),
                                decoration: BoxDecoration(
                                  color: i == _index ? const Color(0xFF1F7A4D) : const Color(0xFFD0D5DD),
                                  borderRadius: BorderRadius.circular(3),
                                ),
                              ),
                          ],
                        ),
                        const Spacer(),
                        if (_index > 0)
                          TextButton(
                            onPressed: _prev,
                            child: const Text('Back'),
                          ),
                        const SizedBox(width: 6),
                        ElevatedButton(
                          onPressed: _next,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: const Color(0xFF1F7A4D),
                            foregroundColor: Colors.white,
                            elevation: 0,
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                          ),
                          child: Text(_index + 1 >= widget.steps.length ? 'Finish' : 'Next'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _SpotlightPainter extends CustomPainter {
  const _SpotlightPainter({required this.targetRect});

  final Rect? targetRect;

  @override
  void paint(Canvas canvas, Size size) {
    final full = Path()..addRect(Offset.zero & size);
    final overlayPaint = Paint()..color = const Color(0xB80F172A);

    if (targetRect == null) {
      canvas.drawPath(full, overlayPaint);
      return;
    }

    final rrect = RRect.fromRectAndRadius(targetRect!, const Radius.circular(14));
    final hole = Path()..addRRect(rrect);
    final dimmed = Path.combine(PathOperation.difference, full, hole);
    canvas.drawPath(dimmed, overlayPaint);

    final glowPaint = Paint()
      ..color = const Color(0x551F7A4D)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 6;
    canvas.drawRRect(rrect, glowPaint);

    final borderPaint = Paint()
      ..color = const Color(0xFF22C55E)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2;
    canvas.drawRRect(rrect, borderPaint);
  }

  @override
  bool shouldRepaint(covariant _SpotlightPainter oldDelegate) => oldDelegate.targetRect != targetRect;
}
