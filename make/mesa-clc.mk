# ANV and HasVK use two native shader tools. Build them once from the same
# Mesa checkout, using the SDK's LLVM 19 and matching Debian 13 headers.
MESA_CLC_RULES := $(lastword $(MAKEFILE_LIST))
MESA_CLC_OBJ := $(OBJ)/obj-mesa-clc
MESA_CLC_ENV := LLVM_CONFIG=llvm-config-19 CFLAGS="-O1" CXXFLAGS="-O1"

# Use the SDK headers directly. Embedded headers leave nonexistent paths in Ninja depfiles.
$(OBJ)/.mesa-clc-build: $(MESA_CLC_RULES) $(SRC)/docker/mesa.Dockerfile $(OBJ)/.mesa-post-source $(OBJ)/.meson-post-source
	env $(MESA_CLC_ENV) $(OBJ)/src-meson/meson.py setup --reconfigure "$(MESA_CLC_OBJ)" "$(MESA_SRC)" \
	    --buildtype=plain --wrap-mode=nodownload -Db_ndebug=true \
	    -Dplatforms= -Dgallium-drivers= -Dvulkan-drivers= -Dopengl=false \
	    -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dgles1=disabled -Dgles2=disabled \
	    -Dllvm=enabled -Dspirv-tools=enabled -Dmesa-clc=enabled -Dinstall-mesa-clc=true \
	    -Dmesa-clc-bundle-headers=auto -Dvalgrind=disabled -Dlibunwind=disabled -Dbuild-tests=false
	+env $(MESA_CLC_ENV) ninja -C "$(MESA_CLC_OBJ)" src/compiler/clc/mesa_clc src/compiler/spirv/vtn_bindgen2
	touch "$@"

mesa-distclean::
	rm -rf "$(MESA_CLC_OBJ)"
	rm -f $(OBJ)/.mesa-clc-build
