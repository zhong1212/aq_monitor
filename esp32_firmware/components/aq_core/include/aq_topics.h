/*
 * aq_topics.h - Bo topic chung cua AirGuard-E9 (firmware ESP32-S3)
 *
 * Nguon: "So do khoi May do chat luong khong khi AI", muc 4.
 *
 * Quy tac:
 *  - Moi task trong firmware CHI trao doi qua aq_bus bang cac topic duoi day
 *    (sensor_task, display_task, ai_task, ota_task, web_server, mqtt_link).
 *  - mqtt_link phan chieu cung cac topic nay ra broker MQTT trong LAN
 *    (tuy chon: thiet bi van chay day du khi khong co broker).
 *  - Muon them/doi topic: sua file nay va bao ca nhom.
 *  - Payload la JSON UTF-8; thoi gian ISO 8601 co mui gio +07:00;
 *    don vi co dinh: ug/m3, ppm, do C, %RH; ten truong viet thuong, khong dau.
 */
#ifndef AQ_TOPICS_H
#define AQ_TOPICS_H

/* ---- 7 topic chinh da chot trong so do khoi ------------------------- */
#define AQ_TOPIC_SENSOR_RAW     "aq/sensor/raw"      /* sensor_task, 5 s             */
#define AQ_TOPIC_SENSOR_MINUTE  "aq/sensor/minute"   /* sensor_task, 60 s            */
#define AQ_TOPIC_STATE          "aq/state"           /* display_task, retain         */
#define AQ_TOPIC_FORECAST       "aq/forecast"        /* ai_task, 60 s                */
#define AQ_TOPIC_ANOMALY        "aq/anomaly"         /* ai_task, khi co su kien      */
#define AQ_TOPIC_PROFILE        "aq/config/profile"  /* web_server, retain, luu NVS  */
#define AQ_TOPIC_OTA_STATUS     "aq/ota/status"      /* ota_task, retain             */

/* ---- Topic bo sung (bo sung cho chuc nang kiem tra cap nhat) ---------- */
/* Lenh "Kiem tra cap nhat" tu web gui sang ota_task. KHONG retain de
 * lenh cu khong bi phat lai moi khi thiet bi khoi dong lai.            */
#define AQ_TOPIC_OTA_CMD        "aq/ota/cmd"
/* Trang thai song/chet cua thiet bi: "online" khi ket noi,
 * "offline" do broker tu phat qua Last Will khi dich vu mat ket noi.    */
#define AQ_TOPIC_SYS_PREFIX     "aq/sys/"
#define AQ_TOPIC_SYS_DEVICE     "aq/sys/airguard-e9"   /* Last Will cua thiet bi */
#define AQ_TOPIC_SYS_WILDCARD   "aq/sys/+"

/* ---- QoS / retain thong nhat --------------------------------------- */
/* QoS 0: mat 1 mau 5 s khong anh huong (mau sau se thay the).
 * QoS 1: du lieu dau vao AI, su kien, cau hinh - khong duoc mat.        */
#define AQ_QOS_SENSOR_RAW     0
#define AQ_QOS_SENSOR_MINUTE  1
#define AQ_QOS_STATE          1
#define AQ_QOS_FORECAST       1
#define AQ_QOS_ANOMALY        1
#define AQ_QOS_PROFILE        1
#define AQ_QOS_OTA_STATUS     1
#define AQ_QOS_OTA_CMD        1
#define AQ_QOS_SYS            1

#define AQ_RETAIN_STATE       1
#define AQ_RETAIN_PROFILE     1
#define AQ_RETAIN_OTA_STATUS  1
#define AQ_RETAIN_SYS         1

/* ---- Ket noi broker trong LAN (dia chi, mat khau dat trong menuconfig) -- */
#define AQ_MQTT_KEEPALIVE_S   30

#endif /* AQ_TOPICS_H */
