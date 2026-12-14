import 'dart:js_interop';

@JS('emtrackGetFlag')
external bool _getFlag(String key);

@JS('emtrackSetFlag')
external void _setFlag(String key, bool value);

const _tourKey = 'emtrack_manager_tour_v1';

bool isGuidedTourCompleted() {
  try {
    return _getFlag(_tourKey);
  } catch (_) {
    return false;
  }
}

void markGuidedTourCompleted() {
  try {
    _setFlag(_tourKey, true);
  } catch (_) {}
}
