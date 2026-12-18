package zwriter.previewfixtures;

import org.zkoss.bind.annotation.BindingParam;
import org.zkoss.bind.annotation.Command;
import org.zkoss.bind.annotation.NotifyChange;
import org.zkoss.zul.ListModelList;

/**
 * ViewModel for {@code preview-fixtures/dropdowns.zul}: every dropdown flavour reports the item
 * it was given in its own property, so the image shows which events reached the server.
 */
public class DropdownViewModel {

    private String combobox = "none";
    private String selectbox = "none";
    private String listbox = "none";
    private String bandbox = "none";
    private final ListModelList<String> colors = new ListModelList<>(new String[] {"Red", "Green"});

    public ListModelList<String> getColors() {
        return colors;
    }

    public String getCombobox() {
        return combobox;
    }

    public String getSelectbox() {
        return selectbox;
    }

    public String getListbox() {
        return listbox;
    }

    public String getBandbox() {
        return bandbox;
    }

    @Command
    @NotifyChange("combobox")
    public void pickCombobox(@BindingParam("item") String item) {
        combobox = item;
    }

    @Command
    @NotifyChange("selectbox")
    public void pickSelectbox(@BindingParam("item") String item) {
        selectbox = item;
    }

    @Command
    @NotifyChange("listbox")
    public void pickListbox(@BindingParam("item") String item) {
        listbox = item;
    }

    @Command
    @NotifyChange("bandbox")
    public void pickBandbox(@BindingParam("item") String item) {
        bandbox = item;
    }
}
