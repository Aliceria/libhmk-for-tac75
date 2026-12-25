#pragma once

// The RY loader and its 512-byte header precede the application.
#define TAC75_APP_BASE 0x08005200u
#define ADC_MUX_ONE_HOT

// The rest readings shift when this board enumerates on USB.
#define MATRIX_USB_SETTLE_MS 150
#define MATRIX_REST_SEED_FROM_ADC
