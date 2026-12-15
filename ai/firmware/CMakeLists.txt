cmake_minimum_required(VERSION 3.16)
# Select reference FC/softmax for physical-board golden-output validation.
# Model weights and the two-LSB acceptance threshold remain unchanged.
set(ESP_NN_BISECT_REF "softmax;fully_connected")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
idf_build_set_property(MINIMAL_BUILD ON)
set(PROJECT_VER "0.1.0")
project(ai_e9_esp32_benchmark)
# TensorFlow 2.22 golden vectors match single-rounding requantization.
# Keep this setting consistent across the TFLM component and its consumers.
idf_component_get_property(aq_tflm_lib espressif__esp-tflite-micro COMPONENT_LIB)
target_compile_definitions(${aq_tflm_lib} PUBLIC TFLITE_SINGLE_ROUNDING=1)
