# web_assets.cmake - Sinh web_assets.c: moi file web thanh mot mang C chuan.
# Thay cho EMBED_TXTFILES + asm("_binary_..."): nhan asm la mo rong GCC
# (MISRA C:2012 Rule 1.2), ten bat dau "_" la ten danh rieng (Rule 21.2).
# Goi: cmake -DOUT=<file.c> -DWEB=<thu_muc_web> -P web_assets.cmake

set(C "/* Tu sinh boi web_assets.cmake tu thu muc web/ - KHONG sua tay. */\n")
string(APPEND C "#include \"web_assets.h\"\n")

function(add_asset FILE NAME)
    file(READ "${WEB}/${FILE}" HEX HEX)
    string(LENGTH "${HEX}" N2)
    math(EXPR N "${N2} / 2")
    string(REGEX REPLACE "([0-9a-f][0-9a-f])" "0x\\1U," BYTES "${HEX}")
    string(APPEND C "\nstatic const uint8_t ${NAME}_data[${N}U] = {\n    ${BYTES}\n};\n")
    string(APPEND C "const aq_web_asset_t ${NAME} = { ${NAME}_data, ${N}U };\n")
    set(C "${C}" PARENT_SCOPE)
endfunction()

add_asset("index.html"       "aq_web_index")
add_asset("app.js"           "aq_web_app")
add_asset("chart.umd.min.js" "aq_web_chart")

# Chi ghi lai khi noi dung doi -> khong bien dich lai thua.
if(EXISTS "${OUT}")
    file(READ "${OUT}" OLD)
else()
    set(OLD "")
endif()
if(NOT "${OLD}" STREQUAL "${C}")
    file(WRITE "${OUT}" "${C}")
endif()
