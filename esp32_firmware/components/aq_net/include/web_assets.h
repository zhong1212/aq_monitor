/*
 * web_assets.h - Trang web nhung trong flash (sinh luc build boi web_assets.cmake).
 * Dung struct {con tro, do dai} de khong khai bao mang extern thieu kich thuoc
 * (MISRA C:2012 Rule 8.11).
 */
#ifndef WEB_ASSETS_H
#define WEB_ASSETS_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    const uint8_t *data;
    size_t         len;
} aq_web_asset_t;

extern const aq_web_asset_t aq_web_index;
extern const aq_web_asset_t aq_web_app;
extern const aq_web_asset_t aq_web_chart;

#endif /* WEB_ASSETS_H */
