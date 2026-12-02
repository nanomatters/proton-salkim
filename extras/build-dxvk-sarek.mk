##
## dxvk-sarek
##

ifeq ($(findstring dxvk-sarek,$(WITHOUT_EXTRAS)),)

# wine builds DLLs with the same names, we need to differentiate the timestamps
DXVK_SAREK_i386_SOURCE_DATE_EPOCH := $(shell expr $(i386_SOURCE_DATE_EPOCH) - 1)
DXVK_SAREK_x86_64_SOURCE_DATE_EPOCH := $(shell expr $(x86_64_SOURCE_DATE_EPOCH) - 1)
DXVK_SAREK_arm64ec_SOURCE_DATE_EPOCH := $(shell expr $(arm64ec_SOURCE_DATE_EPOCH) - 1)

DXVK_SAREK_MESON_ARGS = -Db_ndebug=true --force-fallback-for=libdisplay-info
DXVK_SAREK_i386_MESON_ARGS = --bindir=$(DXVK_SAREK_i386_DST)/lib/wine/dxvk-sarek/i386-windows
DXVK_SAREK_x86_64_MESON_ARGS = --bindir=$(DXVK_SAREK_x86_64_DST)/lib/wine/dxvk-sarek/x86_64-windows
DXVK_SAREK_arm64ec_MESON_ARGS = --bindir=$(DXVK_SAREK_arm64ec_DST)/lib/wine/dxvk-sarek/aarch64-windows
DXVK_SAREK_HOST_DEPENDS = glslang

DXVK_SAREK_i386_CFLAGS = -O3 -mno-avx $(i386_SANITY_FLAGS)
DXVK_SAREK_x86_64_CFLAGS = -O3 -mno-avx
DXVK_SAREK_CPPFLAGS = -msse -msse2
DXVK_SAREK_LDFLAGS = -static -static-libgcc -static-libstdc++

# Compare the checkout with a pristine mirror. Meson uses the patched tree.
$(eval $(call rules-source,dxvk-sarek-upstream,$(SRCDIR)/extras/dxvk-sarek))
DXVK_SAREK_SRC := $(OBJ)/src-dxvk-sarek
DXVK_SAREK_ORIGIN := $(DXVK_SAREK_UPSTREAM_ORIGIN)
DXVK_SAREK_PATCH_DIR := $(SRC)/patches/extras/dxvk-sarek
DXVK_SAREK_PATCHES := $(sort $(wildcard $(DXVK_SAREK_PATCH_DIR)/*.patch))
DXVK_SAREK_HUD_HEADER := src/dxvk/hud/dxvk_hud_process.h

$(eval $(call rules-meson,dxvk-sarek,i386,windows))
$(eval $(call rules-meson,dxvk-sarek,x86_64,windows))
$(eval $(call rules-meson,dxvk-sarek,arm64ec,windows))

$(OBJ)/.dxvk-sarek-upstream-post-source: $(DXVK_SAREK_PATCHES) \
    $(or $(wildcard $(DXVK_SAREK_PATCH_DIR)),$(dir $(DXVK_SAREK_PATCH_DIR)))
	rsync -a --checksum --no-times --delete "$(DXVK_SAREK_UPSTREAM_SRC)/" "$(DXVK_SAREK_SRC)/"
	for patch in $(DXVK_SAREK_PATCHES); do \
	    patch --batch -Np1 -d "$(DXVK_SAREK_SRC)" < "$$patch" || exit 1; \
	done
	sed -re 's#@VCS_TAG@#$(shell git -C "$(DXVK_SAREK_ORIGIN)" describe --always --abbrev=15 --dirty=0)#' \
	    "$(DXVK_SAREK_UPSTREAM_SRC)/version.h.in" > "$(DXVK_SAREK_SRC)/version.h.in"
	mkdir -p $(DST_LIBDIR)/wine/dxvk-sarek
	rm -rf $(DST_LIBDIR)/wine/dxvk-sarek/version
	echo "$(shell git -C $(SRCDIR) submodule status -- extras/dxvk-sarek)" > $(DST_LIBDIR)/wine/dxvk-sarek/version
	touch $@

$(DXVK_SAREK_SRC)/$(DXVK_SAREK_HUD_HEADER): $(SRC)/dxvk/$(DXVK_SAREK_HUD_HEADER) $(OBJ)/.dxvk-sarek-upstream-post-source
	cp "$<" "$@"

$(OBJ)/.dxvk-sarek-post-source: $(DXVK_SAREK_SRC)/$(DXVK_SAREK_HUD_HEADER)

$(OBJ)/.dxvk-sarek-source: $(OBJ)/.dxvk-sarek-post-source
	touch $@

.PHONY: dxvk-sarek-source dxvk-sarek-rebuild
dxvk-sarek-source: $(OBJ)/.dxvk-sarek-source
dxvk-sarek-rebuild: dxvk-sarek-upstream-rebuild
all-source: dxvk-sarek-source

dxvk-sarek-clean:: dxvk-sarek-upstream-clean
dxvk-sarek-distclean:: dxvk-sarek-upstream-distclean
	rm -rf "$(DXVK_SAREK_SRC)"
	rm -f $(OBJ)/.dxvk-sarek-source $(OBJ)/.dxvk-sarek-post-source
clean: dxvk-sarek-clean
distclean: dxvk-sarek-distclean

default_pfx: dxvk-sarek

endif # WITHOUT_EXTRAS
