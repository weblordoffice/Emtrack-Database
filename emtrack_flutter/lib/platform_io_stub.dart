bool fileExistsSync(String path) => false;

Future<String> readFileAsString(String path) {
  throw UnsupportedError('Local file reads are not supported on web.');
}

Future<void> writeFileAsString(String path, String contents) {
  throw UnsupportedError('Local file writes are not supported on web.');
}

int? fileLengthIfExistsSync(String path) => null;

int? countFilesInDirSync(String path) => null;

String pathBaseName(String path) {
  final parts = path.split(RegExp(r'[/\\]')).where((part) => part.isNotEmpty).toList();
  return parts.isEmpty ? path : parts.last;
}
