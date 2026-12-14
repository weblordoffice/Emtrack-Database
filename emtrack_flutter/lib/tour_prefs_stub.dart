bool _tourDoneMemory = false;

bool isGuidedTourCompleted() => _tourDoneMemory;

void markGuidedTourCompleted() {
  _tourDoneMemory = true;
}
