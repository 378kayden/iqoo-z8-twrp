from pathlib import Path
import sys


def apply_edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    if text.count(old) != 1:
        raise SystemExit(f"Expected one patch location in {path}: {old.splitlines()[0]}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


source = Path(sys.argv[1])
header = source.with_name("partitions.hpp")
apply_edit(header, "bool UnMount(bool Display_Error, int flags = 0);",
           "bool UnMount(bool Display_Error, int flags = 0, unsigned int attempts = 1);")
apply_edit(source, "#include <stdio.h>\n", "#include <errno.h>\n#include <stdio.h>\n")
apply_edit(source, "bool TWPartition::UnMount(bool Display_Error, int flags) {",
           "bool TWPartition::UnMount(bool Display_Error, int flags, unsigned int attempts) {")

unmount = """		if (!Symlink_Mount_Point.empty())
			umount2(Symlink_Mount_Point.c_str(), flags);

		umount2(Mount_Point.c_str(), flags);
		if (Is_Mounted()) {
			if (Display_Error)
				gui_msg(Msg(msg::kError, "fail_unmount=Failed to unmount '{1}' ({2})")(Mount_Point)(strerror(errno)));
			else
				LOGINFO("Unable to unmount '%s'\\n", Mount_Point.c_str());
"""
retry_unmount = """		int unmount_error = 0;
		for (unsigned int attempt = 0; attempt < attempts; ++attempt) {
			if (!Symlink_Mount_Point.empty())
				umount2(Symlink_Mount_Point.c_str(), flags);
			const int result = umount2(Mount_Point.c_str(), flags);
			unmount_error = result == 0 ? EBUSY : errno;
			if (!Is_Mounted())
				return true;
			if (unmount_error != EBUSY && unmount_error != EINTR)
				break;
			if (attempt + 1 < attempts)
				usleep(100000);
		}
		if (Is_Mounted()) {
			if (Display_Error)
				gui_msg(Msg(msg::kError, "fail_unmount=Failed to unmount '{1}' ({2})")(Mount_Point)(strerror(unmount_error)));
			else
				LOGINFO("Unable to unmount '%s' (%s)\\n", Mount_Point.c_str(), strerror(unmount_error));
"""
apply_edit(source, unmount, retry_unmount)

anchor = "bool TWPartition::Wipe_Encryption() {\n"
hook = anchor + """
	if (Mount_Point == "/data" &&
	    TWFunc::Exec_Cmd("/system/bin/sh /system/bin/pd2314-pre-format-data.sh") != 0) {
		gui_err("PD2314: Could not stop mcDriverDaemon before formatting Data.");
		return false;
	}
"""
apply_edit(source, anchor, hook)

before_crypto_reset = """#ifdef TW_INCLUDE_CRYPTO
	if (!UnMount(true))
		return false;
	if (Is_Decrypted && !Decrypted_Block_Device.empty()) {"""
apply_edit(source, before_crypto_reset, before_crypto_reset.replace(
    "\tif (!UnMount(true))",
    "\t// Allow the asynchronous MTP storage removal to finish before mkfs.\n"
    "\tif (!UnMount(true, 0, Mount_Point == \"/data\" ? 21 : 1))",
))

# PD2314: metadata 解密的 dm 映射 (/dev/block/dm-10, name=userdata) 在开机时就建好了，
# 与用户是否解锁无关。原逻辑只在 Is_Decrypted 时才删除，导致「未解密直接格式化」时
# mkfs 报 "Error: In use by the system!"。这里改成无条件尝试删除（不存在时失败无妨）。
crypto_delete_old = """	if (Is_Decrypted && !Decrypted_Block_Device.empty()) {
		if (delete_crypto_blk_dev((char*)("userdata")) != 0) {
			LOGERR("Error deleting crypto block device, continuing anyway.\\n");
		}
	}
"""
crypto_delete_new = """	// PD2314: 无条件移除 userdata 的 dm 映射，否则未解密状态下格式化会
	// 报 "Error: In use by the system!"（metadata 解密的 dm 仍然占着原始分区）。
	if (delete_crypto_blk_dev((char*)("userdata")) == 0) {
		LOGINFO("PD2314: removed userdata dm mapping before format\\n");
	} else {
		LOGINFO("PD2314: no userdata dm mapping removed, continuing anyway\\n");
	}
"""
apply_edit(source, crypto_delete_old, crypto_delete_new)
