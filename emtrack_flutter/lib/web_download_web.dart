import 'dart:js_interop';

@JS('emtrackDownload')
external void _emtrackDownload(String url, String? filename);

void triggerBrowserDownload(String url, {String? filename}) {
  _emtrackDownload(url, filename);
}
