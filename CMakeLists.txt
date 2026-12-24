cmake_minimum_required(VERSION 3.10)

# The release version is written in one place, the Version: tag of
# spacegl.spec (2026.12.24.04): --version of the programs and the man pages
# take it from here. They use the text of the tag, not PROJECT_VERSION,
# which drops the leading zeros (.04 becomes .4).
file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/spacegl.spec" SPACEGL_SPEC_VERSION REGEX "^Version:")
string(REGEX REPLACE "^Version:[ \t]*" "" SPACEGL_SPEC_VERSION "${SPACEGL_SPEC_VERSION}")
project(SpaceGL VERSION ${SPACEGL_SPEC_VERSION} LANGUAGES C)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/spacegl.spec")

# --- Standard C e Opzioni di Compilazione ---
set(CMAKE_C_STANDARD 23)
set(CMAKE_C_STANDARD_REQUIRED ON)

# Default to Release build if not specified.
# NOTE: an *empty* cached value (e.g. a build dir configured once with
# -DCMAKE_BUILD_TYPE=) also counts as "not specified": without this
# guard, on an existing cache the test would keep failing while the
# build silently loses -O3 and -D_FORTIFY_SOURCE=2 (which requires at
# least -O1 to be effective). The empty value is normalized to Release
# and written back to the cache so later re-configures keep it.
if(NOT CMAKE_BUILD_TYPE OR CMAKE_BUILD_TYPE STREQUAL "")
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Choose the type of build." FORCE)
    message(STATUS "CMAKE_BUILD_TYPE was not set (or empty): defaulting to Release")
endif()

# Fix OpenGL Policy CMP0072
set(OpenGL_GL_PREFERENCE GLVND)

# Definizioni globali
add_definitions(-D_XOPEN_SOURCE=700)
add_definitions(-DSPACEGL_VERSION="${SPACEGL_SPEC_VERSION}")

# Flag di sicurezza e avvisi (Fedora Compliance)
if(MSVC)
    add_compile_options(/W4)
else()
    # Enable PIE globally
    set(CMAKE_POSITION_INDEPENDENT_CODE ON)
    add_compile_options(-fPIE)
    add_link_options(-pie)

    add_compile_options(-Wall -Wextra -Wpedantic -fstack-protector-strong -Wformat -Wformat-security)
    # -Wshadow (2026.10.31.20): a name hidden by an inner declaration of the
    # same name. The codebase is clean; with SPACEGL_WERROR in CI it stays so.
    add_compile_options(-Wshadow)

    # Warnings as errors (2026.10.31.20, roadmap phase 4). Off by default so
    # that a newer compiler with new warnings never breaks a user's build;
    # the CI matrix turns it on, so no warning can be merged.
    option(SPACEGL_WERROR "Treat compiler warnings as errors" OFF)
    if(SPACEGL_WERROR)
        add_compile_options(-Werror)
    endif()

    # Line coverage (2026.10.31.24, roadmap phase 6): gcov instrumentation
    # of every target; the CI "coverage" job builds with it, runs ctest and
    # measures src/server with gcovr against tests/coverage_threshold.txt.
    option(SPACEGL_COVERAGE "Build with gcov line coverage instrumentation" OFF)
    if(SPACEGL_COVERAGE)
        add_compile_options(--coverage -O0 -g)
        add_link_options(--coverage)
    endif()
    
    # Build-type-specific flags. Every CMake build type gets explicit flags
    # so that no configuration silently falls through to no-optimization
    # (which would lose -O3 in RelWithDebInfo and -Os in MinSizeRel).
    #
    # -D_FORTIFY_SOURCE=2 requires at least -O1 to be effective; it is
    # applied to every optimized build (Release, RelWithDebInfo, MinSizeRel).
    # At -O0 it is a no-op that #warns from <features.h> on every TU.
    if(CMAKE_BUILD_TYPE STREQUAL "Release")
        add_compile_options(-O3 -D_FORTIFY_SOURCE=2)
    elseif(CMAKE_BUILD_TYPE STREQUAL "Debug")
        add_compile_options(-O0 -g)
    elseif(CMAKE_BUILD_TYPE STREQUAL "RelWithDebInfo")
        add_compile_options(-O2 -g -D_FORTIFY_SOURCE=2)
    elseif(CMAKE_BUILD_TYPE STREQUAL "MinSizeRel")
        add_compile_options(-Os -D_FORTIFY_SOURCE=2)
    else()
        message(WARNING
            "Unknown CMAKE_BUILD_TYPE='${CMAKE_BUILD_TYPE}'. "
            "Using Release flags (-O3 -D_FORTIFY_SOURCE=2).")
        add_compile_options(-O3 -D_FORTIFY_SOURCE=2)
    endif()

    add_link_options(-Wl,-z,relro,-z,now)
endif()

# --- Ricerca Dipendenze ---
find_package(Threads REQUIRED)
find_package(OpenMP REQUIRED)
find_package(OpenSSL REQUIRED)
find_package(OpenGL REQUIRED)
find_package(PkgConfig REQUIRED)

# Ncurses via PkgConfig
pkg_check_modules(NCURSES REQUIRED ncurses)

# GLFW e Vulkan per spacegl_vulkan
#
# Vulkan SDK resolution: a CHAIN, implemented in ONE shared module so
# that this file and the standalone tests/CMakeLists.txt can never drift
# apart (cmake/SpaceGLVulkanSDK.cmake, see its header for the full
# policy). The first usable entry wins:
#   1. the VULKAN_SDK environment variable (explicit per-machine
#      override; set and usable, it wins over everything)
#   2. the pinned default SDK (project decision, default
#      /home/nick/dev/c/vulkan-sdk/1.4.363.0/x86_64) - reproducible
#      builds: headers, loader and glslc from the same SDK.
#      Disable: -DUSE_DEFAULT_VULKAN_SDK=OFF
#   3. the system Vulkan (find_package(Vulkan) - official config or
#      CMake's FindVulkan module - then the distro VulkanLoader package)
# The from-source loader exports the target Vulkan::Loader: it is
# exposed as the alias Vulkan::Vulkan (nome ufficiale) used by targets
# and tests.
list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
include(SpaceGLVulkanSDK)
spacegl_find_vulkan_sdk()
pkg_check_modules(GLFW REQUIRED glfw3)

# --- Include Directories ---
include_directories(include ${OPENSSL_INCLUDE_DIR} ${OPENGL_INCLUDE_DIR} ${NCURSES_INCLUDE_DIRS} ${GLFW_INCLUDE_DIRS})

# --- Vulkan Shader Compiler Helper ---
# glslc is a hard requirement: there is NO automatic fallback to
# glslangValidator on purpose (different CLI and SPIR-V defaults), so a
# missing compiler must fail loudly with an actionable message.
# The compiler follows the SAME chain as the SDK: the glslc of the
# resolved SDK root is searched first (headers, loader and compiler from
# the same SDK), then the system PATH (on the system leg, PATH alone).
if(SpaceGL_VULKAN_SDK_ROOT STREQUAL "")
    find_program(GLSLC_EXECUTABLE glslc)
else()
    find_program(GLSLC_EXECUTABLE glslc HINTS "${SpaceGL_VULKAN_SDK_ROOT}/bin")
    if(NOT GLSLC_EXECUTABLE)
        find_program(GLSLC_EXECUTABLE glslc)
    endif()
endif()
if(NOT GLSLC_EXECUTABLE)
    message(FATAL_ERROR
        "glslc not found in the resolved SDK nor in PATH - it is REQUIRED to compile the Vulkan shaders\n"
        "(assets/shaders/shader.vert / shader.frag -> SPIR-V).\n"
        "\n"
        "Install it with your distribution package manager, e.g.:\n"
        "  Fedora/RHEL     : dnf install glslc\n"
        "  Debian/Ubuntu   : apt install glslc\n"
        "\n"
        "or build it from source: https://github.com/google/shaderc\n"
        "(build target: glslc, then put the binary on PATH).\n"
        "\n"
        "Alternative (manual, not done automatically): compile the shaders\n"
        "with glslangValidator -V -o <name>.spv and place the result in\n"
        "the ${SPV_OUTPUT_DIR}/ directory.")
endif()

set(SHADER_SOURCES 
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/shader.vert" 
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/shader.frag"
    # GPU-driven path (GDD): compute cull/expand/final passes + the
    # SSBO-based scene vertex/fragment shaders (common code in
    # assets/shaders/gdd_common.glsl). Used when SPACEGL_GPD=1.
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_cull.comp"
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_expand.comp"
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_final.comp"
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_scene.vert"
    "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_scene.frag"
)
set(SPV_OUTPUT_DIR "${CMAKE_BINARY_DIR}/shaders")
file(MAKE_DIRECTORY ${SPV_OUTPUT_DIR})

foreach(SHADER ${SHADER_SOURCES})
    get_filename_component(SHADER_NAME ${SHADER} NAME)
    set(SPV_FILE "${SPV_OUTPUT_DIR}/${SHADER_NAME}.spv")
    # The GDD compute shaders #include the shared gdd_common.glsl (and
    # gdd_expand.comp also gdd_ops.glsl): recompile them when those
    # change, and give glslc the include dir.
    if(SHADER MATCHES "gdd_(cull|expand|final)\.comp$")
        set(SHADER_EXTRA_DEPENDS
            "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_common.glsl"
            "${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders/gdd_ops.glsl")
        set(SHADER_INCLUDE_FLAG "-I${CMAKE_CURRENT_SOURCE_DIR}/assets/shaders")
    else()
        set(SHADER_EXTRA_DEPENDS "")
        set(SHADER_INCLUDE_FLAG "")
    endif()
    add_custom_command(
        OUTPUT ${SPV_FILE}
        COMMAND ${GLSLC_EXECUTABLE} ${SHADER_INCLUDE_FLAG} ${SHADER} -o ${SPV_FILE}
        DEPENDS ${SHADER} ${SHADER_EXTRA_DEPENDS}
        COMMENT "Compiling shader ${SHADER_NAME}"
    )
    list(APPEND SHADER_SPV_FILES ${SPV_FILE})
endforeach()

add_custom_target(spacegl_shaders ALL DEPENDS ${SHADER_SPV_FILES})

# libatomic: clang (unlike gcc) does not link it automatically, and its
 # OpenMP codegen emits __atomic_* calls for `#pragma omp atomic` on
 # 64-bit fields (logic.c energy drain) — with gcc the same symbols come
 # from libgcc. Link it explicitly when the driver resolves it (shared
 # resolution in cmake/SpaceGLAtomic.cmake) so the clang matrix legs
 # (and the clang fuzz target) link.
include(SpaceGLAtomic)
spacegl_find_atomic_lib()

# --- Definizione Target ---

set(COMMON_LIBS Threads::Threads OpenMP::OpenMP_C OpenSSL::Crypto m rt)
if(SG_ATOMIC_LIB)
    list(APPEND COMMON_LIBS ${SG_ATOMIC_LIB})
endif()

# 1. spacegl_server
# Explicit source list (no file(GLOB): a new file in src/server/ would
# otherwise be silently ignored until CMake is re-run, and this build
# tree does not use CONFIGURE_DEPENDS). Add new server sources here.
set(SERVER_SRCS
    src/spacegl_server.c
    src/sg_tls.c
    src/sglog.c
    src/telemetry_server.c
    src/server/commands.c
    src/server/conn.c
    src/server/galaxy.c
    src/server/galaxy_index.c
    src/server/galaxy_io.c
    src/server/galaxy_file.c
    src/server/galaxy_names.c
    src/server/globals.c
    src/server/log.c
    src/server/logic.c
    src/server/logic_npc.c
    src/server/logic_events.c
    src/server/lrs_grid.c
    src/server/nav_math.c
    src/server/net.c
    src/server/packets.c
    src/server/quad_index.c
    src/server/targets.c
    src/server/threadpool.c
)
add_executable(spacegl_server ${SERVER_SRCS})
# TLS 1.3 on the game port (src/sg_tls.c, wire revision 5): libssl for the
# server and the deck only.
target_link_libraries(spacegl_server ${COMMON_LIBS} OpenSSL::SSL)
# -Wconversion on the server (2026.10.31.26, roadmap phase 4): every
# implicit conversion that can change a value or a sign is written as an
# explicit cast (275 sites, machine code unchanged). With SPACEGL_WERROR in
# CI a new one fails the build. The deck, the viewers and the tools follow
# one directory at a time (DEVELOPMENT.md section 9).
if(NOT MSVC)
    target_compile_options(spacegl_server PRIVATE -Wconversion)
endif()

# 1b. spacegl_telemetry
add_executable(spacegl_telemetry src/spacegl_telemetry.c)
target_link_libraries(spacegl_telemetry ${COMMON_LIBS} ${NCURSES_LIBRARIES})

# 2. spacegl_client
add_executable(spacegl_client src/spacegl_client.c src/sg_tls.c src/sglog.c)
target_link_libraries(spacegl_client ${COMMON_LIBS} OpenSSL::SSL)

# 3. spacegl_3dview
add_executable(spacegl_3dview src/spacegl_3dview.c src/gl_loader.c src/glut_compat.c src/spacegl_extras_glfw.c src/sglog.c)
target_link_libraries(spacegl_3dview ${COMMON_LIBS} ${GLFW_LIBRARIES} ${OPENGL_LIBRARIES} GLU)

# 4. spacegl_viewer
add_executable(spacegl_viewer src/spacegl_viewer.c src/server/galaxy_file.c)
target_link_libraries(spacegl_viewer ${COMMON_LIBS})

# 5. spacegl_hud
add_executable(spacegl_hud src/spacegl_hud.c src/sglog.c)
target_link_libraries(spacegl_hud ${COMMON_LIBS} ${NCURSES_LIBRARIES})

# -Wconversion on the deck and the text tools (2026.10.31.32, roadmap
# phase 4), as on the server: the command deck, the telemetry console,
# the galaxy inspector, the HUD, the diagnostics tool. The graphical
# viewers follow below (2026.10.31.34).
if(NOT MSVC)
    foreach(t spacegl_client spacegl_telemetry spacegl_viewer spacegl_hud)
        target_compile_options(${t} PRIVATE -Wconversion)
    endforeach()
endif()

set(VULKAN_SRCS
    src/vulkan_main.c
    src/vulkan_device.c
    src/vulkan_scene.c
    src/vulkan_render.c
    src/vulkan_gdd_build.c
    src/vulkan_gdd_render.c
    src/sglog.c
)
add_executable(spacegl_vulkan ${VULKAN_SRCS})
target_link_libraries(spacegl_vulkan ${COMMON_LIBS} Vulkan::Vulkan ${GLFW_LIBRARIES})
add_dependencies(spacegl_vulkan spacegl_shaders)
# -Wconversion on both graphical viewers (2026.10.31.34, roadmap phase 4):
# with it every program of the project is under the flag (the tests are not).
if(NOT MSVC)
    target_compile_options(spacegl_vulkan PRIVATE -Wconversion)
    target_compile_options(spacegl_3dview PRIVATE -Wconversion)
endif()

# 7. spacegl_diag
add_executable(spacegl_diag src/spacegl_diag.c)
target_link_libraries(spacegl_diag ${COMMON_LIBS} ${NCURSES_LIBRARIES})
if(NOT MSVC)
    target_compile_options(spacegl_diag PRIVATE -Wconversion)   # see spacegl_hud above
endif()

# --- Unit tests (tests/) ---
# The test suite is part of the main build, gated by an option (default ON):
# with it, the 12 unit tests are configured/built alongside the 8 product
# targets and run with `ctest --test-dir <build-dir>`. This is deliberate
# gating, not a formality: gdd_mesh compares the gdd_*.spv that the
# spacegl_shaders target just compiled against the CPU reference, so a
# shader change that breaks the GPU contract now fails every local build
# (and the RPM %check, which runs this very tree) instead of surviving
# until someone runs the suite by hand. Disable: -DSPACEGL_BUILD_TESTS=OFF
option(SPACEGL_BUILD_TESTS "Build the tests/ unit suite (run it with ctest)" ON)
if(SPACEGL_BUILD_TESTS)
    enable_testing()
    add_subdirectory(tests)
endif()

# --- Developer convenience targets ---
# `cmake --build build --target spacegl` builds all 8 product targets.
add_custom_target(${CMAKE_PROJECT_NAME}
    DEPENDS spacegl_server spacegl_client spacegl_3dview spacegl_viewer
            spacegl_hud spacegl_vulkan spacegl_diag spacegl_telemetry)

# `cmake --build build --target check` runs the full local dev loop:
# build everything, then run the entire test suite. One command.
add_custom_target(check
    COMMAND ${CMAKE_CTEST_COMMAND} --output-on-failure
    DEPENDS ${CMAKE_PROJECT_NAME}
    WORKING_DIRECTORY ${CMAKE_BINARY_DIR}
    USES_TERMINAL
    COMMENT "Running full test suite (ctest --output-on-failure)"
)
if(TARGET run-all)
    add_dependencies(check run-all)
endif()

# --- Installazione ---

include(GNUInstallDirs)

install(TARGETS spacegl_server spacegl_client spacegl_3dview spacegl_viewer spacegl_hud spacegl_vulkan spacegl_diag spacegl_telemetry
        RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})

install(PROGRAMS spacegl-server spacegl-client spacegl-diag
        DESTINATION ${CMAKE_INSTALL_BINDIR})

# Optional systemd unit for the server (2026.11.01.12): installed, never
# enabled by the build or the package (systemctl enable --now
# spacegl-server). systemd/spacegl-server.service.in documents its setup.
option(SPACEGL_INSTALL_SYSTEMD_UNIT "Install the optional spacegl-server.service systemd unit" ON)
set(SPACEGL_SYSTEMD_UNITDIR "${CMAKE_INSTALL_PREFIX}/lib/systemd/system"
    CACHE PATH "Directory of the systemd system units (the RPM passes %{_unitdir})")
set(SPACEGL_UNIT_BINDIR "${CMAKE_INSTALL_FULL_BINDIR}")
configure_file(systemd/spacegl-server.service.in ${CMAKE_BINARY_DIR}/spacegl-server.service @ONLY)
if(SPACEGL_INSTALL_SYSTEMD_UNIT AND CMAKE_SYSTEM_NAME STREQUAL "Linux")
    install(FILES ${CMAKE_BINARY_DIR}/spacegl-server.service DESTINATION ${SPACEGL_SYSTEMD_UNITDIR})
endif()

install(FILES ${SHADER_SPV_FILES}
        DESTINATION ${CMAKE_INSTALL_DATADIR}/spacegl/shaders)

# The man pages carry @VERSION@ in their header: filled in here.
set(VERSION "${SPACEGL_SPEC_VERSION}")
foreach(page
        spacegl_server.1
        spacegl_client.1
        spacegl_3dview.1
        spacegl_viewer.1
        spacegl_vulkan.1
        spacegl_hud.1
        spacegl_diag.1
        spacegl_telemetry.1
        spacegl-server.1
        spacegl-client.1
        spacegl-diag.1)
    configure_file(man/man1/${page} ${CMAKE_BINARY_DIR}/man/man1/${page} @ONLY)
    install(FILES ${CMAKE_BINARY_DIR}/man/man1/${page} DESTINATION ${CMAKE_INSTALL_MANDIR}/man1)
endforeach()
