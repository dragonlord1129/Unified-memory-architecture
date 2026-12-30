# Optional KD240 setup helpers

An already configured PYNQ board only needs the matching notebook kit. These scripts are separate from the experiment. Read them before running any privileged operation.

- `install-kd240-pynq.sh` checks Ubuntu 22.04 on a KD240 and installs Kria-PYNQ if needed. It also supports an SSH destination.
- `flash-kd240.sh` **erases a USB-backed card** after explicit confirmation. This historical procedure is specific to the original 31,117,541,376-byte card geometry and image. Set KD240_MOUNT, KD240_UUID and KD240_SERIAL independently and check the target before use.
- `kria-share.sh` is for a Linux host with BIND and a NetworkManager profile named Kria-Shared. It can change the listening configuration and activate the link. Set KD240_GATEWAY and KD240_INTERFACE and use `--check` to inspect the proposed change first.

Machine-specific identifiers have been replaced with required inputs. Only syntax checks have been performed on the portable scripts.
