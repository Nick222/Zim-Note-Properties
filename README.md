# Note Properties

**Note Properties** is a plugin for [Zim Desktop Wiki](https://zim-wiki.org/) that allows users to search notebook pages by their properties and perform bulk operations on search results.

## Features

### Search by note properties

Search for pages using various properties, including:

- Page name and full page path
- Internal page title
- Creation date (`Creation-Date`)
- Displayed creation date (`Создано`)
- Journal date
- File timestamps (birth time, modification time, and change time)
- File size
- Tags

### Flexible search conditions

- Combine multiple conditions using **AND** and **OR** logic, including nested condition groups.
- Use date ranges and relative date periods in search conditions.
- Search for pages containing a specific tag or multiple tags.
- Find pages containing any or all of the selected tags.
- Find pages with no tags or at least one tag.

### Search results

- View matching pages and their properties in a separate results window.
- Sort results by page name and full path.
- Distinguish between regular property values and special states: absent values, not applicable properties, and errors.
- View error details when a property cannot be determined.
- Sort special states after regular values.

### Bulk operations

The plugin currently supports bulk tag addition:

1. Select pages in the search results.
2. Choose **Add Tags**.
3. Enter one or more tags.
4. Review the proposed changes in the preview window.
5. Confirm the operation.

The preview displays the proposed changes and allows individual pages to be excluded before the operation starts.

The plugin checks pages again immediately before modifying them. Container pages without their own content and placeholder pages are not modified.

**Important:** If an operation is interrupted, pages already saved remain modified. Changes are not automatically rolled back.

### Operation logs

Bulk operations generate TSV log files containing the affected page paths and operation results.

Logs are stored in the plugin's `logs` directory.

## Installation

1. Copy the `note_properties` directory into your Zim plugins directory:

   ```text
   ~/.local/share/zim/plugins/
   ```

2. Restart Zim.
3. Open **Edit → Preferences → Plugins**.
4. Enable **Note Properties**.

## Requirements

- [Zim Desktop Wiki](https://zim-wiki.org/)
- GTK 3
- Python and PyGObject versions compatible with your Zim installation

Developed and tested with Zim 0.77.2.

## Project status

The plugin is under active development.

Currently implemented:
- Searching pages by properties
- Combining search conditions
- Searching by tags
- Bulk tag addition
- Operation preview and logging

Bulk tag removal and replacement are not currently implemented.

## License

This project is licensed under the MIT License. See the `LICENSE.md` file for details.
