# AI model setup

The optional local detector uses Intel Open Model Zoo's `person-vehicle-bike-detection-2004` model. Its classes are person, vehicle, and bike. Open Model Zoo is licensed under Apache 2.0. Model details and output format are documented at https://github.com/openvinotoolkit/open_model_zoo/tree/master/models/intel/person-vehicle-bike-detection-2004.

Download the FP16 XML and BIN files from the official Open Model Zoo storage and place them in the `models/person-vehicle-bike-detection-2004/` subfolder with these exact names:

- `person-vehicle-bike-detection-2004.xml`
- `person-vehicle-bike-detection-2004.bin`

Official files:

- https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1/person-vehicle-bike-detection-2004/FP16/person-vehicle-bike-detection-2004.xml
- https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1/person-vehicle-bike-detection-2004/FP16/person-vehicle-bike-detection-2004.bin

The expected folder layout is `models/person-vehicle-bike-detection-2004/person-vehicle-bike-detection-2004.xml` and the matching `.bin` beside it.

Keep the model files in this directory. They are excluded from Git because model weights are separate assets. When the app starts, it reads the model locally and performs inference on the CPU. No video is sent to a cloud service.

The app uses OpenCV's frontal-face cascade to blur detected faces in preview frames. This identifies face-shaped regions only. It does not match or identify people.

