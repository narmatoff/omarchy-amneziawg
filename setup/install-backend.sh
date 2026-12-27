#!/usr/bin/bash
set -euo pipefail
umask 077

readonly backend="omarchy-amneziawg-backend"
readonly backend_version="1.1.1-1"
readonly asset="$backend-$backend_version-any.pkg.tar.xz"
readonly backend_commit="0ad902c2c4b880f4a9d03bc90a4137ff7cc40095"
readonly sha256="364e2b581a14900a9cdd4868be1a8fdfccf6837601e06464e3d80e36e69458e4"
readonly repository="https://github.com/narmatoff/omarchy-amneziawg"
readonly profile_dir="/etc/amnezia/amneziawg"
readonly access_group="omarchy-amneziawg"
readonly language="${1:-en}"
scratch=""

say() {
    if [[ ${language%%-*} == ru ]]; then
        printf '%s\n' "$2"
    else
        printf '%s\n' "$1"
    fi
}

pause() {
    say "Press Enter to close." "Нажмите Enter, чтобы закрыть окно."
    read -r _ || true
}

finish() {
    local status=$?
    if [[ -n $scratch ]]; then
        if [[ -f $scratch/$asset ]]; then unlink -- "$scratch/$asset"; fi
        rmdir -- "$scratch"
    fi
    if (( status != 0 && status != 130 )) && [[ -t 0 ]]; then
        say "Setup stopped. You can retry from the AmneziaWG panel." "Настройка прервана. Её можно повторить из панели AmneziaWG."
        pause
    fi
}
trap finish EXIT
trap 'exit 130' INT

if (( EUID == 0 )) || [[ ! -t 0 ]]; then
    say "Open setup as your desktop user in an Omarchy terminal." "Запустите настройку от своего пользователя в терминале Omarchy." >&2
    exit 1
fi

if [[ -L /etc/amnezia || -L $profile_dir ]]; then
    say "Check the system profile directory. It must be a real directory." "Проверьте каталог профилей. Для установки нужен обычный каталог." >&2
    exit 1
fi

installed=$(pacman -Q -- "$backend" 2>/dev/null || true)
if [[ -z $installed ]] || (( $(vercmp "${installed#* }" "$backend_version") < 0 )); then
    if [[ -n $installed ]]; then
        active=$(systemctl list-units --no-pager --no-legend --state=active,activating,deactivating,reloading \
            'awg-quick@*.service' 'omarchy-amneziawg@*.service')
        if [[ -n $active ]]; then
            say "Disconnect active AmneziaWG tunnels before upgrading the backend." "Отключите активные туннели AmneziaWG перед обновлением системного компонента."
            exit 1
        fi
    fi
    scratch=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/omarchy-amneziawg.XXXXXXXX")
    say "Downloading the backend built from reviewed commit $backend_commit." "Загружаю системный пакет из проверенного коммита $backend_commit."
    curl --disable --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --max-time 90 --max-filesize 1048576 --output "$scratch/$asset" \
        "$repository/releases/download/backend-v1.1.1/$asset"
    if ! printf '%s  %s\n' "$sha256" "$scratch/$asset" | /usr/bin/sha256sum --check --status; then
        say "The package checksum differs from the reviewed build." "Контрольная сумма пакета отличается от проверенной сборки." >&2
        exit 1
    fi
fi

declare -a awg_packages=() repo_packages=() aur_packages=()
pacman -T -- amneziawg-tools >/dev/null || awg_packages+=(amneziawg-tools)
if [[ ! -x /usr/bin/amneziawg-go && ! -d /sys/module/amneziawg ]] && ! modinfo amneziawg >/dev/null 2>&1; then
    awg_packages+=(amneziawg-go)
fi
if ! command -v resolvconf >/dev/null && systemctl is-active --quiet systemd-resolved.service; then
    repo_packages+=(systemd-resolvconf)
fi
if ! command -v nft >/dev/null && ! command -v iptables >/dev/null; then
    repo_packages+=(nftables)
fi
for pkg in "${awg_packages[@]}"; do
    if pacman -Si -- "$pkg" >/dev/null 2>&1; then
        repo_packages+=("$pkg")
    else
        aur_packages+=("$pkg")
    fi
done

desktop_user=$(id -un)
say "Setting up the AmneziaWG system component and granting access to $desktop_user." "Настраиваю системный компонент AmneziaWG и доступ для $desktop_user."
if (( ${#repo_packages[@]} )); then
    omarchy pkg add "${repo_packages[@]}"
fi
if (( ${#aur_packages[@]} )); then
    say "Installing these dependencies from the AUR: ${aur_packages[*]}." "Устанавливаю зависимости из AUR: ${aur_packages[*]}."
    omarchy pkg aur add "${aur_packages[@]}"
fi
if [[ -n $scratch ]]; then
    sudo /usr/bin/pacman -U --needed -- "$scratch/$asset"
fi
if [[ $(stat -c '%u:%a' -- "$profile_dir" 2>/dev/null || true) != '0:700' ]]; then
    sudo /usr/bin/install -d -m 0700 -o root -g root -- "$profile_dir"
fi
if ! id -nG "$desktop_user" | tr ' ' '\n' | grep -Fx "$access_group" >/dev/null; then
    sudo /usr/bin/gpasswd --add "$desktop_user" "$access_group"
fi

if /usr/bin/omarchy-amneziawg access status >/dev/null; then
    say "AmneziaWG is ready. Open the shield in the bar to manage your profiles." "AmneziaWG готов. Откройте значок щита на панели для управления профилями."
elif ! id -nG | tr ' ' '\n' | grep -Fx "$access_group" >/dev/null; then
    say "Sign out and back in to apply the desktop access group." "Выйдите из сеанса и войдите снова, чтобы применить права доступа."
else
    say "Could not read AmneziaWG status. Open the shield to see the error." "Не удалось прочитать состояние AmneziaWG. Откройте значок щита, чтобы увидеть ошибку."
fi
pause
