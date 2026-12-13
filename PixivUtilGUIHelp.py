"""Help texts for the PixivUtil2 GUI's "?" buttons.

Settings are explained by README.md's config section (read at runtime, so they
follow upstream); EXTRA_SETTING_HELP covers the options the README leaves out.
"""
import re
import textwrap

EXTRA_SETTING_HELP = {
    "disableLog": "Set to True to stop writing pixivutil.log. Useful if the log grows too large, "
                  "but you lose the details needed to report problems.",
    "disableScreenClear": "Set to True to stop PixivUtil2 from clearing the console screen between menus.",
    "filenameMangaInfoFormat": "Like filenameInfoFormat, but for the info file of manga (multi-page) posts. "
                               "Empty = use filenameMangaFormat.",
    "filenameFormatNovel": "Like filenameFormat, but for downloaded novels.",
    "useTranslatedTag": "Set to True to use Pixiv's translated tag names (in the language set by "
                        "tagTranslationLocale) in %tags% for filenames, when a translation exists.",
    "tagTranslationLocale": "Language for translated tags, e.g. en, zh, zh_tw, ko. "
                            "Used by useTranslatedTag and the tag metadata mode (m4).",
    "cf_clearance": "Cloudflare cookie for FANBOX. Filled in automatically by "
                    "\"Log in to Pixiv + FANBOX (browser)\". It only works together with the matching useragent "
                    "and expires after a while or when your IP changes; log in again then.",
    "cf_bm": "Cloudflare bot-management cookie for FANBOX (__cf_bm). Filled in automatically by "
             "\"Log in to Pixiv + FANBOX (browser)\", together with cf_clearance.",
    "autoAddSeries": "Automatically save manga series information to the database when getting metadata.",
    "downloadCover": "Set to True to download the cover image of FANBOX posts.",
    "gifParam": "ffmpeg parameters used when converting ugoira (animations) to GIF (createGif).",
    "apngParam": "ffmpeg parameters used when converting ugoira (animations) to APNG (createApng).",
    "verboseOutput": "Set to True to show all of ffmpeg's output while converting ugoira, instead of only progress lines.",
}

# Appended to the README text where that is too short to act on
SETTING_NOTES = {
    "downloadListDirectory": "'.' means the app folder. list.txt for mode 4 is read from here, and the "
                             "'downloaded on <date>' lists (createDownloadLists, IrfanView) are written here.",
    "useList": "When on, list.txt is imported into the database every time PixivUtil2 starts (member IDs and custom "
               "folders). Leave it off unless you edit list.txt by hand; the Download tab's 'Import list file into "
               "database' does the same once.",
    "processFromDb": "Only affects mode 4 (Download from list). On: the artists come from the database (everyone you "
                     "downloaded before); with dayLastUpdated (DownloadControl) only those not updated in that many "
                     "days, 0 = all. Off: the artists come from list.txt. Members in ignore_list.txt are skipped either way.",
    "rootDirectory": "'.' means the app folder, so downloads are deleted together with it. Set e.g. D:\\Pixiv to keep "
                     "them apart. Each artist gets a subfolder named by the Filename settings.",
    "downloadAvatar": "Windows Explorer then shows the avatar as the artist folder's thumbnail.",
    "useSuppressTags": "suppress_tags.txt is in the app folder, one tag per line (edit it in the List files tab). "
                       "Handy to keep tags like R-18 out of filenames; the tags stay on Pixiv and in the database.",
}

PAGES = ("Empty = the numberOfPage setting. If the end page is smaller than the start page, "
         "it counts as a number of pages after the start page.")
FIELD_HELP = {
    "ids": "One or more IDs, separated by spaces or commas. The ID is the number at the end of the URL: "
           "pixiv.net/users/12345 (member), pixiv.net/artworks/12345 (image), pixiv.net/user/1/series/12345 "
           "(manga series), pixiv.net/novel/show.php?id=12345 (novel). For FANBOX creators, use the name from "
           "fanbox.cc/@name or name.fanbox.cc.",
    "member": "The artist's member ID: the number in pixiv.net/users/<ID>.",
    "tags": "Tags to search for, as in Pixiv's search box. Several tags separated by spaces must all match.",
    "tags_csv": "Tags to look up, separated by commas.",
    "title": "Text to search for in titles and captions.",
    "tag_filter": "Only use works that have this tag. Leave empty for all works.",
    "group": "The Pixiv group (circle) ID.",
    "limit": "Maximum number of works to download from the group.",
    "external": "Also download images that group members posted from outside Pixiv.",
    "post_pages": "How many pages of your FANBOX 'latest posts from creators you support' feed to download.",
    "list_name": "A list file to import into the database: one member ID per line, optionally followed by a "
                 "custom save folder (same format as list.txt).",
    "sp": "The first page of results to download (default 1).",
    "ep": "The last page of results to download. 0 = no limit. " + PAGES,
    "sketch": "Also download the artist's Pixiv Sketch posts.",
    "wildcard": "Partial tag match: also find tags that contain your text ('cat' finds 'black cat'). "
                "Off = only the exact tag.",
    "tag_sort": "Order of the search results. date_d = newest first, date = oldest first. "
                "popular_d, popular_male_d and popular_female_d need Pixiv Premium.",
    "start_date": "Only works posted on or after this date (YYYY-MM-DD). Empty = no limit.",
    "end_date": "Only works posted on or before this date (YYYY-MM-DD). Empty = no limit.",
    "bcl": "Skip works with fewer bookmarks than this. Empty = no minimum.",
    "private": "Which bookmarks to use. n = public only, y = public and private, o = private only.",
    "image_tag": "Filter by the work's own tags instead of the tags you gave the bookmark.",
    "list_file": "The list file to read. Empty = the default file for this mode (list.txt, tags.txt or the "
                 "listPathFanbox setting). Relative paths are read from the downloadListDirectory setting.",
    "export_file": "The file to write the exported list to.",
    "use_pixiv": "Include Pixiv works: n = no, y = yes, o = only Pixiv.",
    "use_fanbox": "Include FANBOX posts: n = no, y = yes, o = only FANBOX.",
    "use_sketch": "Include Pixiv Sketch posts: n = no, y = yes, o = only Sketch.",
    "tmf": "Which tags to save metadata for. none = all tags, pixpedia = only tags with a Pixpedia article, "
           "translation = only tags with a translation, pixpedia_or_translation = either.",
    "batch_file": "A JSON file listing several download jobs to run one after another (experimental). "
                  "Each job has an 'enabled' flag and the options of one download mode.",
    "rank_mode": "Which ranking: daily, weekly, monthly, rookie (newcomers), original (original works), "
                 "male / female (popular with male / female users).",
    "rank_mode_r18": "Which R-18 ranking. Your Pixiv account must have R-18 content enabled.",
    "rank_content": "Type of works: all, illust (illustrations), ugoira (animations) or manga.",
    "rank_date": "Get the ranking of a past day (YYYYMMDD). Empty = the latest ranking.",
    "page_from": "The first page to download (default 1).",
    "page_to": "The last page to download. 0 = no limit. " + PAGES,
    "new_mode": "Type of new works: illust (illustrations) or manga.",
    "max_page": "How many pages of Pixiv's newest works to download. 0 = no limit.",
}

MODE_HELP = {
    "1": "Downloads all works of one or more artists. Each artist's works go into their own folder "
         "(see the Filename settings).",
    "2": "Downloads single works by their image (artwork) ID.",
    "3": "Downloads the results of a tag search, like Pixiv's search page.",
    "4": "Downloads the works of many artists in one go: from the database (artists you downloaded before) "
         "or from list.txt, depending on the processFromDb setting.",
    "5": "Downloads the works of every artist you follow on Pixiv.",
    "6": "Downloads the works you bookmarked on Pixiv.",
    "7": "Runs a tag search for every tag in a list file (one tag per line, default tags.txt).",
    "8": "Downloads the newest works of the artists you follow (Pixiv's 'Following' feed).",
    "9": "Searches titles and captions instead of tags and downloads the results.",
    "10": "Downloads one artist's works that have a given tag.",
    "11": "Downloads the works another member bookmarked (their public bookmarks).",
    "12": "Downloads works posted in a Pixiv group.",
    "13": "Downloads all chapters of a manga series.",
    "14": "Downloads novels by their novel ID.",
    "15": "Downloads all novels of a novel series.",
    "16": "Downloads a Pixiv ranking (daily, weekly, ...).",
    "17": "Downloads an R-18 Pixiv ranking. Your account must have R-18 content enabled.",
    "18": "Downloads Pixiv's newest works from all artists (site-wide).",
    "19": "Downloads unlisted works, whose ID is the long code in pixiv.net/artworks/unlisted/<ID>.",
    "m1": "Saves the information (title, tags, stats...) of an artist's works to the database, without downloading images.",
    "m2": "Saves the information of single works to the database, without downloading images.",
    "m3": "Saves the information of a manga series to the database, without downloading images.",
    "m4": "Saves tag information (Pixpedia article, translations) to the database.",
    "f1": "Downloads the posts of every FANBOX creator you support (pay).",
    "f2": "Downloads the posts of one or more FANBOX creators.",
    "f3": "Downloads single FANBOX posts by post ID (the number in fanbox.cc/@name/posts/<ID>).",
    "f4": "Downloads the posts of every FANBOX creator you follow.",
    "f5": "Downloads the posts of the FANBOX creators listed in a file (the listPathFanbox setting, one creator per line).",
    "f6": "Downloads the Pixiv works of FANBOX creators, looked up by their FANBOX name.",
    "f7": "Downloads the newest posts from your FANBOX home feed of supported creators.",
    "s1": "Downloads the Pixiv Sketch posts of one or more creators.",
    "s2": "Downloads single Pixiv Sketch posts by post ID.",
    "b": "Runs several downloads described in a JSON job file, one after another (experimental).",
    "l": "Writes a list of everything in the local database (image IDs) to a text file.",
    "e": "Writes the list of artists you follow on Pixiv to a text file (usable as list.txt).",
    "m": "Writes the list of artists another member follows to a text file.",
    "p": "Writes the list of your bookmarked works to a text file.",
    "i": "Adds the members in a list file to the database, so mode 4 (with processFromDb) includes them.",
    "u": "Re-creates the animation files (WebM, GIF, ...) of downloaded ugoira using the current FFmpeg and Ugoira "
         "settings. It asks for confirmation in the console.",
    "d": "Opens PixivUtil2's database manager. It is a text menu: answer its questions in the console below.",
    "c": "Prints the current config.ini settings to the console.",
}

TAB_HELP = {
    "Login": "Signs you in without copying cookies by hand. A browser window opens on Pixiv's login page; sign in "
             "there as usual (e-mail, Google, passkey...). Once you are signed in the window closes by itself and "
             "the session cookie is saved to config.ini (the 'cookie' setting).\n\n"
             "\"Pixiv + FANBOX\" then also opens FANBOX and saves its cookies (cookieFanbox, cf_clearance, cf_bm) "
             "plus the browser's useragent, which FANBOX's Cloudflare protection requires.\n\n"
             "If the window does not close after you signed in, use its menu: Login > I'm signed in.\n"
             "Your password is never seen or stored by PixivUtil2; nothing is kept by the login window.",
    "Database": "Shows the contents of PixivUtil2's database (db.sqlite, or the dbPath setting): the artists, "
                "works, tags and posts it has downloaded. Pick a table and search in all its columns. "
                "This view is read-only.\n\n"
                "To change or clean up the database (delete members, remove entries for deleted files, export lists...), "
                "use \"Database manager (interactive)\" and answer its menu in the console.",
    "List files": "Edit the text files PixivUtil2 reads:\n"
                  "• list.txt: member IDs for mode 4, one per line, optionally followed by a custom save folder.\n"
                  "• tags.txt: tags for mode 7, one per line.\n"
                  "• listfanbox.txt: FANBOX creators for mode f5, one per line.\n"
                  "• batch_job.json: jobs for batch mode b.\n"
                  "Other lists you can open: blacklist_tags.txt, blacklist_members.txt, blacklist_titles.txt "
                  "(used with the useBlacklist* settings), suppress_tags.txt (useSuppressTags) and ignore_list.txt "
                  "(members mode 4 skips).",
    "Console": "Shows what PixivUtil2 prints while it runs. When it asks a question, type the answer in the Input "
               "box and press Enter. Stop ends the running task. Save log writes the console text to a file.",
}


def readme_setting_help(readme_text):
    """{option name in lower case: text} from README.md's config section ('- option' entries under '## [Section]')."""
    docs, name = {}, None
    start = readme_text.find("## [")
    if start < 0:
        return {}
    for line in readme_text[start:].splitlines():
        match = re.match(r"- (\w+)\s*$", line)
        if match:
            name = match.group(1).lower()
            docs.setdefault(name, [])
        elif line.startswith("# "):
            break  # end of the config section
        elif name:
            docs[name].append(line)
    syntax = readme_text.split("# Filename Format Syntax", 1)[1].split("\n# ", 1)[0].strip() \
        if "# Filename Format Syntax" in readme_text else ""
    docs = {k: textwrap.dedent("\n".join(v)).strip() for k, v in docs.items() if "\n".join(v).strip()}
    return {k: v + ("\n\nFilename Format Syntax\n" + syntax if syntax and "Filename Format Syntax" in v else "")
            for k, v in docs.items()}
